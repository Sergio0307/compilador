"""Fase 4: intérprete de Instinct

Ejecuta un turno completo de una criatura ya compilada, con su presupuesto
de 100 instrucciones. El mundo (world/) llama a
`Interpreter.run_turn(creature, world)`; aquí no se conoce el terreno ni la
simulación, solo el contrato que ya usan los nodos del AST y las acciones:

    ctx.resolve / ctx.binary / ctx.unary / ctx.call_function   (ast_nodes)
    ctx.creature / ctx.world / ctx.state                       (actions)

Las tres piezas:

    Program            aplanado de bloques -> instrucciones + etiquetas
    CreatureExecution  estado persistente entre turnos (pc, variables, waiting)
    EvalContext        el contrato de arriba

Nada de esto importa world/: el mundo entra por parámetro.
"""

from lang.actions import ACTION_BY_NAME
from lang.ast_nodes import Assign, Call, Goto, IfGoto
from lang.catalog import CONSTANTS, PERCEPTIONS
from lang.errors import RuntimeFault
from lang.values import binary, is_truthy, require_numbers, unary

MAX_INSTRUCTIONS = 100


# --------------------------------------------------------------------------
# Funciones reservadas (spec 2.6)
# --------------------------------------------------------------------------


def _require_coords(fname, x, y, line=None, col=None, filename=None):
    """see()/name() esperan coordenadas numéricas, no texto."""
    require_numbers([x, y], line=line, col=col, filename=filename, context=fname)


def _see(ctx, args, line=None, col=None, filename=None):
    x, y = args
    _require_coords("see", x, y, line, col, filename)
    return ctx.world.see(ctx.creature, x, y)


def _name(ctx, args, line=None, col=None, filename=None):
    x, y = args
    _require_coords("name", x, y, line, col, filename)
    return ctx.world.name_at(ctx.creature, x, y)


FUNCTION_BY_NAME = {"see": _see, "name": _name}


# --------------------------------------------------------------------------
# Programa y estado de la criatura
# --------------------------------------------------------------------------


class Program:
    """Instrucciones lineales de una especie y dónde caen sus etiquetas.

    Los bloques vienen en orden de inserción y el primero es 'start:'
    (garantiza el parser), así que aplanar es directo. Las etiquetas nunca
    están dentro de `instructions`: son fronteras de bloque, por eso no
    hace falta un handler para Label.
    """

    def __init__(self, instructions, labels):
        self.instructions = instructions
        self.labels = labels

    @classmethod
    def from_species(cls, species):
        instructions, labels = [], {}
        for label, block in species.blocks.items():
            labels[label] = len(instructions)
            instructions.extend(block.instructions)
        return cls(instructions, labels)

    def __len__(self):
        return len(self.instructions)


class CreatureExecution:
    """Estado de ejecución de una criatura, persistente entre turnos."""

    def __init__(self, program, entry="start"):
        self.program = program
        self.pc = program.labels.get(entry, 0)  # índice en instructions
        self.variables = {}  # memoria propia
        self.waiting = 0  # turnos dormidos por wait(n)


# --------------------------------------------------------------------------
# Contexto de evaluación: el contrato de los .evaluate y de las acciones
# --------------------------------------------------------------------------


class EvalContext:
    def __init__(self, creature, world, state):
        self.creature = creature
        self.world = world
        self.state = state
        self.filename = getattr(creature.species_def, "filename", "<unknown>")

    def resolve(self, name, line=None, col=None):
        """Variable propia -> constante -> percepción; si no, error."""
        if name in self.state.variables:
            return self.state.variables[name]
        if name in CONSTANTS:
            return CONSTANTS[name]
        if name in PERCEPTIONS:
            try:
                return self.world.perception(self.creature, name)
            except RuntimeFault as fault:
                if fault.line is None:
                    raise RuntimeFault(
                        fault.message,
                        line=line, col=col, filename=self.filename,
                        code=fault.code,
                    ) from None
                raise
        raise RuntimeFault(
            f"variable '{name}' leída antes de asignarse",
            line=line,
            col=col,
            filename=self.filename,
            code="E_RUN_002",
        )

    def binary(self, op, a, b, line=None, col=None):
        return binary(op, a, b, line, col, self.filename)

    def unary(self, op, value, line=None, col=None):
        return unary(op, value, line, col, self.filename)

    def call_function(self, name, arg_values, line=None, col=None):
        impl = FUNCTION_BY_NAME.get(name)
        if impl is None:
            raise RuntimeFault(
                f"función desconocida '{name}'",
                line=line,
                col=col,
                filename=self.filename,
                code="E_RUN_006",
            )
        return impl(self, arg_values, line, col, self.filename)


# --------------------------------------------------------------------------
# Intérprete
# --------------------------------------------------------------------------


class Interpreter:
    def __init__(self):
        self.actions = ACTION_BY_NAME
        self._handlers = {  # despacho por tipo, sin ifs
            Goto: self._do_goto,
            IfGoto: self._do_if,
            Assign: self._do_assign,
            Call: self._do_call,
        }

    def run_turn(self, creature, world):
        """Ejecuta el turno actual. Puede lanzar RuntimeFault: el mundo lo
        captura, mata al bicho y lo registra."""
        state = creature.execution
        if state.waiting > 0:  # aún dormido: se salta el turno
            state.waiting -= 1
            return
        instructions = state.program.instructions
        if not instructions:  # 'start:' vacío: no hay nada
            return

        # Spec 2.7.6: si el turno anterior llegó al final del archivo,
        # se continúa desde start: en ESTE turno.
        if state.pc >= len(instructions) or state.pc < 0:
            state.pc = state.program.labels.get("start", 0)

        world.update_perceptions(creature)  # spec 2.7.2: snapshot
        ctx = EvalContext(creature, world, state)

        for _ in range(MAX_INSTRUCTIONS):
            # Llegar al final del archivo termina el turno actual; el próximo
            # turno envolverá a start: (spec 2.7.6).
            if state.pc >= len(instructions):
                return
            instr = self._fetch(state)
            if self._execute(instr, ctx, state):
                return
        # Presupuesto agotado sin acción: el turno termina aquí (como wait(1)).

    def _fetch(self, state):
        """Lectura pura: devuelve instrucción en pc actual (sin side-effects)."""
        return state.program.instructions[state.pc]

    def _execute(self, instr, ctx, state):
        handler = self._handlers.get(type(instr))
        if handler is None:
            raise RuntimeFault(
                f"instrucción desconocida: {instr!r}",
                line=getattr(instr, "line", None),
                col=getattr(instr, "col", None),
                filename=ctx.filename,
                code="E_RUN_006",
            )
        return handler(instr, ctx, state)

    # Manejadores: devuelven True si consumen el turno.

    def _do_goto(self, instr, ctx, state):
        target = state.program.labels.get(instr.label)
        if target is None:
            raise RuntimeFault(
                f"etiqueta inexistente '{instr.label}' en goto",
                line=instr.line,
                col=instr.col,
                filename=ctx.filename,
                code="E_RUN_003",
            )
        state.pc = target
        return False

    def _do_if(self, instr, ctx, state):
        if is_truthy(instr.condition.evaluate(ctx)):
            target = state.program.labels.get(instr.label)
            if target is None:
                raise RuntimeFault(
                    f"etiqueta inexistente '{instr.label}' en if-goto",
                    line=instr.line,
                    col=instr.col,
                    filename=ctx.filename,
                    code="E_RUN_003",
                )
            state.pc = target
        else:
            state.pc += 1
        return False

    def _do_assign(self, instr, ctx, state):
        state.variables[instr.name] = instr.expr.evaluate(ctx)
        state.pc += 1
        return False

    def _do_call(self, instr, ctx, state):
        args = [arg.evaluate(ctx) for arg in instr.args]
        action = self.actions.get(instr.name)
        if action is None:
            raise RuntimeFault(
                f"acción desconocida '{instr.name}'",
                line=instr.line,
                col=instr.col,
                filename=ctx.filename,
                code="E_RUN_006",
            )
        consumes = action.execute(ctx, args, instr.line, instr.col, ctx.filename)
        state.pc += 1
        return consumes
