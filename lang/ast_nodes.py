from dataclasses import dataclass, field

from lang.values import is_truthy

@dataclass
class SpeciesDef:
    """Toda la definición de una especie (un archivo .ins)."""
    name: str                   # "Uruk" (vacío si faltó la clave; fase 3)
    faction: str                # "isengard" (vacío si faltó la clave; fase 3)
    health: int                 # 80 (0 si faltó o no es número; fase 3)
    vision: int                 # 6  (ídem)
    lifespan: int               # 400 (ídem)
    blocks: dict                # {"start": Block, "wander": Block, ...}
    header: list                # [(clave, valor, línea), ...] crudo: lo valida la fase 3
    line: int = 0               # línea donde aparece 'creature'
    col: int = 0                # columna donde aparece 'creature'
    filename: str = ""          # nombre del archivo fuente
    header_kinds: list = field(default_factory=list)  # ["name", "number", ...] por entrada


@dataclass
class Block:
    """Un bloque de comportamiento, encabezado por una etiqueta."""
    label: str                  # "start", "wander", "bite", ...
    instructions: list          # [IfGoto, Goto, Call, ...]


# Instrucciones


@dataclass
class Label:
    """name: — marca un punto al que se puede saltar. No consume turno."""
    name: str                   # "wander", "bite", "start", ...
    line: int = 0               # línea donde aparece la etiqueta
    col: int = 0                # columna donde aparece la etiqueta


@dataclass
class IfGoto:
    """if COND goto LABEL"""
    condition: object           # nodo de expresión
    label: str                  # "flee"
    line: int = 0
    col: int = 0


@dataclass
class Goto:
    """goto LABEL"""
    label: str                  # "start"
    line: int = 0
    col: int = 0


@dataclass
class Call:
    """move(...), say(...), consume(...), etc."""
    name: str                   # "move", "say", "consume", ...
    args: list                  # [expr, expr, ...]
    line: int = 0
    col: int = 0

    def evaluate(self, ctx):
        """Dentro de una expresión, un Call es una función reservada
        (see, name, ...): el contexto evalúa los argumentos y la resuelve.
        Como instrucción, en cambio, el intérprete la trata como acción y
        usa sus `args` sin pasar por aquí."""
        return ctx.call_function(
            self.name,
            [arg.evaluate(ctx) for arg in self.args],
            self.line,
            self.col,
        )


@dataclass
class Assign:
    """name = expr"""
    name: str                   # "home_x"
    expr: object                # nodo de expresión
    line: int = 0               # línea del '='
    col: int = 0                # columna del '='


# Expresiones


@dataclass
class Number:
    """80, 6, 400, 15..."""
    value: int
    line: int = 0               # línea donde aparece el literal
    col: int = 0                # columna donde aparece el literal

    def evaluate(self, ctx):
        """Un literal entero se evalúa a sí mismo."""
        return self.value


@dataclass
class String:
    """"meat is back on the menu" (sin las comillas)"""
    value: str
    line: int = 0               # línea donde aparece el literal
    col: int = 0                # columna donde aparece el literal

    def evaluate(self, ctx):
        """Un literal de texto se evalúa a sí mismo."""
        return self.value


@dataclass
class Identifier:
    """health, enemy_dist, GROUND, random, start..."""
    name: str
    line: int = 0               # línea donde aparece el identificador
    col: int = 0                # columna donde aparece el identificador

    def evaluate(self, ctx):
        """Variable propia, percepción o constante: lo resuelve el contexto."""
        return ctx.resolve(self.name, self.line, self.col)


@dataclass
class BinaryOp:
    """a + b, a < b, a and b, etc."""
    op: str                     # "+", "-", "<", "==", "and", "or", ...
    left: object                # nodo de expresión
    right: object               # nodo de expresión
    line: int = 0               # línea del operador
    col: int = 0                # columna del operador

    def evaluate(self, ctx):
        """Evalúa con cortocircuito para and/or; el resto vía ctx.binary."""
        if self.op == "and":
            if not is_truthy(self.left.evaluate(ctx)):
                return 0
            return 1 if is_truthy(self.right.evaluate(ctx)) else 0
        if self.op == "or":
            if is_truthy(self.left.evaluate(ctx)):
                return 1
            return 1 if is_truthy(self.right.evaluate(ctx)) else 0
        return ctx.binary(
            self.op,
            self.left.evaluate(ctx),
            self.right.evaluate(ctx),
            self.line,
            self.col,
        )


@dataclass
class ChainedComparison:
    """a < b < c: evalúa cada operando una sola vez y corta al primer falso."""
    operands: list              # [expr, expr, ...]
    operators: list             # [(simbolo, linea, col), ...]
    line: int = 0
    col: int = 0

    def evaluate(self, ctx):
        left = self.operands[0].evaluate(ctx)
        for (symbol, line, col), right_node in zip(self.operators, self.operands[1:]):
            right = right_node.evaluate(ctx)
            if not ctx.binary(symbol, left, right, line, col):
                return 0
            left = right
        return 1


@dataclass
class UnaryOp:
    """-a, not a"""
    op: str                     # "-", "not"
    operand: object             # nodo de expresión
    line: int = 0               # línea del operador
    col: int = 0                # columna del operador

    def evaluate(self, ctx):
        """Evalúa el operando y aplica el operador unario."""
        return ctx.unary(self.op, self.operand.evaluate(ctx), self.line, self.col)