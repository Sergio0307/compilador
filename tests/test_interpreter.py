# lang/test_interpreter.py
"""Tests del intérprete contra un mundo falso (FakeWorld).

FakeWorld solo cumple la interfaz que el intérprete espera del mundo: no
simula nada, únicamente registra las llamadas y devuelve valores
programados. Así se prueba el intérprete en aislamiento, sin depender de
world/ (que aún no existe).
"""

from lang.compiler import compile_species
from lang.interpreter import Interpreter, Program, CreatureExecution
from lang.errors import RuntimeFault
from lang.actions import ACTION_BY_NAME
from lang.catalog import ACTIONS, CONSTANTS


HEADER = ["creature X", "faction f", "health 10", "vision 3", "lifespan 100"]


class FakeCreature:
    """Lo único que el intérprete pide a la criatura es su execution."""

    def __init__(self):
        self.execution = None
        # Para EvalContext.filename
        class _SpeciesDef:
            filename = "test.ins"
        self.species_def = _SpeciesDef()


class FakeWorld:
    """Cumple la interfaz que el intérprete espera del mundo: no simula
    nada, únicamente registra las llamadas y devuelve valores programados."""

    def __init__(self):
        self.calls = []          # [accion, ...] registradas
        self.perceptions = {}    # nombre -> valor del snapshot
        self.see_values = {}     # (x, y) -> valor de see()
        self.name_values = {}    # (x, y) -> texto de name()
        self.update_count = 0    # veces que se hizo el snapshot

    def update_perceptions(self, creature):
        self.update_count += 1

    def perception(self, creature, name):
        return self.perceptions.get(name, 0)

    def see(self, creature, x, y):
        self.calls.append(("see", x, y))
        return self.see_values.get((x, y), 0)

    def name_at(self, creature, x, y):
        self.calls.append(("name", x, y))
        return self.name_values.get((x, y), "")

    def move(self, creature, dx, dy, speed):
        self.calls.append(("move", dx, dy, speed))

    def attack(self, creature, dx, dy, damage):
        self.calls.append(("attack", dx, dy, damage))

    def consume(self, creature, dx, dy, damage, heal):
        self.calls.append(("consume", dx, dy, damage, heal))

    def reproduce(self, creature, dx, dy, health):
        self.calls.append(("reproduce", dx, dy, health))

    def roar(self, creature, value):
        self.calls.append(("roar", value))

    def say(self, creature, value):
        self.calls.append(("say", value))


def make_creature(body):
    """Compila 'cabecera + cuerpo' y devuelve (criatura, estado)."""
    src = "".join(line + "\n" for line in HEADER) + "start:\n" + body
    species = compile_species(src, "t.ins")
    creature = FakeCreature()
    execution = CreatureExecution(Program.from_species(species))
    creature.execution = execution
    return creature, execution


def run_turns(body, turns=1, world=None):
    """Corre N turnos y devuelve (criatura, estado, mundo falso)."""
    creature, execution = make_creature(body)
    world = world or FakeWorld()
    interp = Interpreter()
    for _ in range(turns):
        interp.run_turn(creature, world)
    return creature, execution, world


def expect_fault(body, fragment):
    """Un turno con `body` debe lanzar RuntimeFault con `fragment` y línea."""
    creature, _ = make_creature(body)
    world = FakeWorld()
    try:
        Interpreter().run_turn(creature, world)
    except RuntimeFault as e:
        assert fragment in str(e), f"esperaba {fragment!r} en: {e}"
        assert e.line is not None, "el error no trae línea"
        print("  OK:", e)
        return e
    raise AssertionError("debía lanzar RuntimeFault")


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------

def test_action_registry():
    """Las 7 acciones del catálogo tienen su clase registrada."""
    print("=== registro de acciones ===")
    assert len(ACTIONS) == 7 and len(ACTION_BY_NAME) == 7
    for name, arity in ACTIONS.items():
        assert name in ACTION_BY_NAME, name
        assert ACTION_BY_NAME[name].arity == arity, name
    print("  OK, 7 acciones registradas con su aridad")
    print("=== registro de acciones OK ===\n")


def test_action_turn():
    """Una acción consume el turno; el pc avanza a la instrucción siguiente."""
    print("=== turno con acción ===")
    _, execution, world = run_turns("move(1, 0, 2)\ngoto start\n")
    assert world.calls == [("move", 1, 0, 2)], world.calls  # el goto no corrió
    assert world.update_count == 1, world.update_count
    assert execution.pc == 1, execution.pc
    print("  OK, move aplicado y percepciones actualizadas una vez")
    print("=== turno con acción OK ===\n")


def test_say_no_consume():
    """say es la única acción que no consume turno: sigue hasta la acción."""
    print("=== say no consume ===")
    _, _, world = run_turns('say("hi")\nmove(1, 0, 1)\n')
    assert world.calls == [("say", "hi"), ("move", 1, 0, 1)], world.calls
    print("  OK, say y move en el mismo turno")
    print("=== say no consume OK ===\n")


def test_wait():
    """wait(n): el turno actual + n-1 turnos dormidos (n=3 -> 2, 1, 0)."""
    print("=== wait ===")
    creature, execution = make_creature("wait(3)\n")
    world = FakeWorld()
    interp = Interpreter()
    sleeping = []
    for _ in range(3):
        interp.run_turn(creature, world)
        sleeping.append(execution.waiting)
    assert sleeping == [2, 1, 0], sleeping
    # dormir no gasta snapshot: solo el primer turno actualizó percepciones
    assert world.update_count == 1, world.update_count
    # el cuarto turno despierta y vuelve a ejecutar wait
    interp.run_turn(creature, world)
    assert execution.waiting == 2, execution.waiting
    assert world.update_count == 2, world.update_count
    print("  OK, sueño 2 -> 1 -> 0, despierta en el 4º sin gastar snapshot")
    print("=== wait OK ===\n")


def test_instruction_budget_100():
    """Sin acción, el turno corta a las 100 líneas."""
    print("=== tope de 100 líneas ===")
    _, execution, world = run_turns("n = 0\nloop:\nn = n + 1\ngoto loop\n")
    assert execution.variables["n"] == 50, execution.variables
    assert world.update_count == 1, world.update_count
    print("  OK, cortó a las 100 líneas (n = 50)")
    print("=== tope de 100 líneas OK ===\n")


def test_wrap_next_turn():
    """Al llegar al final del archivo se termina el turno y se envuelve al siguiente."""
    _, _, world = run_turns('say("a")\n', turns=1)
    says = sum(1 for c in world.calls if c == ("say", "a"))
    assert says == 1, says
    _, _, world2 = run_turns('say("a")\n', turns=2)
    says2 = sum(1 for c in world2.calls if c == ("say", "a"))
    assert says2 == 2, says2
    print("=== envolver en el turno siguiente OK ===\n")


def test_say_loop_respects_instruction_budget():
    """say + goto start no llega a EOF: corta al presupuesto de 100 líneas."""
    _, _, world = run_turns('say("a")\ngoto start\n', turns=1)
    says = sum(1 for c in world.calls if c == ("say", "a"))
    assert says == 50, says  # 2 instrucciones por vuelta, 100 en total
    print("=== tope con bucle say OK ===\n")


def test_memory_across_turns():
    """Las variables propias persisten: el turno 2 lee lo que dejó el 1."""
    print("=== memoria entre turnos ===")
    body = ("count = 0\n"
            "loop:\n"
            "count = count + 1\n"
            "if count < 3 goto loop\n"
            "wait(1)\n"
            "after:\n"
            "say(count)\n")
    _, execution, world = run_turns(body, turns=2)
    assert execution.variables["count"] == 3, execution.variables
    # el turno 1 espera con count=3; el 2 retoma en 'say(count)' sin resetear
    assert ("say", 3) in world.calls, world.calls
    print("  OK, contó hasta 3 y el turno 2 leyó el valor del turno 1")
    print("=== memoria entre turnos OK ===\n")


def test_see_constants():
    """see() y las constantes (GROUND) se resuelven y comparan bien."""
    print("=== see y constantes ===")
    world = FakeWorld()
    world.see_values[(1, 0)] = CONSTANTS["GROUND"]
    _, _, world = run_turns(
        'if see(1, 0) == GROUND goto win\nsay("perdi")\nwin:\nwait(1)\n',
        world=world,
    )
    assert ("see", 1, 0) in world.calls, world.calls
    assert not any(c == ("say", "perdi") for c in world.calls), "no saltó"
    print("  OK, see(resp) == GROUND -> saltó a win")
    print("=== see y constantes OK ===\n")


def test_name_function():
    """name() se resuelve dentro de una expresión y compara texto."""
    print("=== función name ===")
    world = FakeWorld()
    world.name_values[(1, 2)] = "Rock"
    _, _, world = run_turns(
        'if name(1, 2) == "Rock" goto hit\nsay("rock")\nhit:\nwait(1)\n',
        world=world,
    )
    assert ("name", 1, 2) in world.calls, world.calls
    assert not any(c == ("say", "rock") for c in world.calls), "no saltó"
    print("  OK, name() llamada y comparada")
    print("=== función name OK ===\n")


def test_perception():
    """Las percepciones se leen desde el snapshot del mundo."""
    print("=== percepción ===")
    world = FakeWorld()
    world.perceptions["health"] = 5
    _, _, world = run_turns(
        "if health < 10 goto low\nwait(1)\nlow:\nmove(1, 0, 1)\n",
        world=world,
    )
    assert ("move", 1, 0, 1) in world.calls, world.calls
    print("  OK, health=5 -> saltó a low y ejecutó move")
    print("=== percepción OK ===\n")


def test_other_actions():
    """attack, consume y reproduce aplican con sus direcciones."""
    print("=== attack / consume / reproduce ===")
    _, _, world = run_turns(
        "attack(1, -1, 5)\nconsume(0, 0, 3, 4)\nreproduce(-1, 0, 20)\n",
        turns=3,
    )
    for expected in (("attack", 1, -1, 5),
                     ("consume", 0, 0, 3, 4),
                     ("reproduce", -1, 0, 20)):
        assert expected in world.calls, (expected, world.calls)
    print("  OK:", [c for c in world.calls if c[0] != "see"])
    print("=== attack / consume / reproduce OK ===\n")


def test_roar_say_accept_numbers():
    """roar y say aceptan cualquier valor, incluidos números."""
    print("=== roar/say con números ===")
    _, _, world = run_turns("say(7)\nroar(42)\n")
    assert ("say", 7) in world.calls, world.calls
    assert ("roar", 42) in world.calls, world.calls
    print("  OK, say(7) y roar(42)")
    print("=== roar/say con números OK ===\n")


def test_logical_truthiness():
    """and/or/not normalizan a 0/1 con la noción de verdad."""
    print("=== lógica ===")
    _, execution, world = run_turns(
        'if 0 or "" goto wrong\nflag = 1 and 5\nflag2 = not 1\n'
        'wait(1)\nwrong:\nsay("mal")\n'
    )
    assert execution.variables["flag"] == 1, execution.variables
    assert execution.variables["flag2"] == 0, execution.variables
    assert not any(c == ("say", "mal") for c in world.calls), "no saltó"
    print("  OK, 0 or \"\" es falso, 1 and 5 es 1 y not 1 es 0")
    print("=== lógica OK ===\n")


def test_runtime_errors():
    """Los errores de ejecución lanzan RuntimeFault con su fragmento."""
    print("=== errores en tiempo de ejecución ===")
    cases = [
        ("z = 1 / 0\n",              "división por cero"),
        ("if foo > 0 goto start\n",  "antes de asignarse"),
        ("move(2, 0, 1)\n",          "dirección fuera de rango"),
        ('z = 1 + "a"\n',            "'+' a número y texto"),
        ('move("a", 0, 1)\n',        "se esperaba un número"),
        ('if 1 == "a" goto start\n', "'==' a número y texto"),
    ]
    for body, fragment in cases:
        expect_fault(body, fragment)
    print("=== errores en tiempo de ejecución OK ===\n")


def test_error_with_line():
    """El error de ejecución reporta la línea del código."""
    print("=== línea del error ===")
    e = expect_fault("z = 1 / 0\n", "división por cero")
    assert e.line == 7, e.line  # 5 de cabecera + 'start:' + la división
    print("  OK, línea reportada:", e.line)
    print("=== línea del error OK ===\n")


def test_wait_nonpositive_counts_as_one():
    """Spec 2.4: wait(n) con n < 1 cuenta como wait(1), sin matar a la criatura."""
    for body in ("wait(0)\nwait(1)\n", "wait(-3)\nwait(1)\n"):
        creature, execution, world = run_turns(body, turns=1)
        assert len(world.calls) == 0
        assert execution.waiting == 0, execution.waiting
        assert execution.pc == 1, execution.pc
        assert world.update_count == 1
    print("=== wait no positivo OK ===\n")


def test_short_circuit_logical_operators():
    """and/or no evalúan el lado derecho cuando no hace falta."""
    body = (
        "if 0 and (1 / 0) goto mal\n"
        "if 1 or (1 / 0) goto bien\n"
        "mal:\nwait(1)\n"
        "bien:\nwait(1)\n"
    )
    _, _, world = run_turns(body, turns=1)
    assert all(c != ("say", "mal") for c in world.calls)
    assert world.update_count == 1
    print("=== cortocircuito lógico OK ===\n")


class CountingWorld(FakeWorld):
    def __init__(self):
        super().__init__()
        self.random_reads = 0

    def perception(self, creature, name):
        if name == "random":
            self.random_reads += 1
            return 50
        return super().perception(creature, name)


def test_chained_comparison_evaluates_middle_once():
    """0 < random < 100 lee random una sola vez."""
    world = CountingWorld()
    _, _, world = run_turns(
        "if 0 < random < 100 goto ok\nsay(0)\nok:\nwait(1)\n",
        world=world,
    )
    assert world.random_reads == 1, world.random_reads
    assert not any(c[0] == "say" for c in world.calls)
    print("=== comparación encadenada OK ===\n")


def test_empty_program():
    """'start:' sin instrucciones: el guard corta el turno sin crashear."""
    print("=== programa vacío ===")
    creature, execution = make_creature("")
    world = FakeWorld()
    Interpreter().run_turn(creature, world)
    assert world.update_count == 0, world.update_count  # sale antes del snapshot
    assert execution.pc == 0, execution.pc
    print("  OK, no crashea y no gasta turno")
    print("=== programa vacío OK ===\n")


def main():
    test_action_registry()
    test_action_turn()
    test_say_no_consume()
    test_wait()
    test_instruction_budget_100()
    test_wrap_next_turn()
    test_say_loop_respects_instruction_budget()
    test_memory_across_turns()
    test_wait_nonpositive_counts_as_one()
    test_short_circuit_logical_operators()
    test_chained_comparison_evaluates_middle_once()
    test_see_constants()
    test_name_function()
    test_perception()
    test_other_actions()
    test_roar_say_accept_numbers()
    test_logical_truthiness()
    test_runtime_errors()
    test_error_with_line()
    test_empty_program()
    print("TODOS LOS TESTS DEL INTÉRPRETE OK")


if __name__ == "__main__":
    main()
