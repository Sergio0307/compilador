# lang/test_semantics.py
from lang.lexer import Lexer
from lang.parser import Parser
from lang.semantics import SemanticAnalyzer
from lang.compiler import compile_species
from lang.errors import SemanticErrors


def build(header_lines, body="start:\nwait(1)\n"):
    """Arma un .ins: cabecera (lista de líneas) + cuerpo."""
    return "".join(line + "\n" for line in header_lines) + body


def analyze_source(src, filename="t.ins"):
    """Corre léxica + sintáctica + semántica y devuelve la lista de errores."""
    species = Parser(Lexer(src, filename).tokenize(), filename).parse_species()
    return SemanticAnalyzer(filename).analyze(species)


VALID = ["creature X", "faction f", "health 10", "vision 1", "lifespan 50"]


def test_valid_header():
    """Las cinco claves correctas -> sin errores."""
    print("=== cabecera válida ===")
    errors = analyze_source(build(VALID))
    assert errors == [], errors
    print("  OK, 0 errores")
    print("=== cabecera válida OK ===\n")


def test_missing_one():
    """Falta una clave obligatoria -> se rechaza (decisión A)."""
    print("=== falta una clave ===")
    header = ["creature X", "health 10", "vision 1", "lifespan 50"]  # falta faction
    errors = analyze_source(build(header))
    assert len(errors) == 1, errors
    assert "faction" in str(errors[0])
    assert errors[0].line == 1  # línea de 'creature'
    print("  OK:", errors[0])
    print("=== falta una clave OK ===\n")


def test_missing_several():
    """Faltan varias claves -> se acumulan todos los errores."""
    print("=== faltan varias ===")
    errors = analyze_source(build(["creature X"]))  # faltan faction, health, vision, lifespan
    assert len(errors) == 4, errors
    text = " ".join(str(e) for e in errors)
    for key in ("faction", "health", "vision", "lifespan"):
        assert key in text, key
    assert all(e.line == 1 for e in errors)
    print("  OK, 4 errores acumulados")
    print("=== faltan varias OK ===\n")


def test_unknown_key():
    """Clave que no existe -> error con su línea."""
    print("=== clave desconocida ===")
    header = VALID + ["color green"]
    errors = analyze_source(build(header))
    assert len(errors) == 1, errors
    assert "color" in str(errors[0]) and "desconocida" in str(errors[0])
    assert errors[0].line == 6
    print("  OK:", errors[0])
    print("=== clave desconocida OK ===\n")


def test_duplicate_key():
    """Clave repetida -> error en la línea de la repetición."""
    print("=== clave duplicada ===")
    header = ["creature X", "faction f", "health 10", "health 20", "vision 1", "lifespan 50"]
    errors = analyze_source(build(header))
    assert len(errors) == 1, errors
    assert "duplicada" in str(errors[0]) and "health" in str(errors[0])
    assert errors[0].line == 4
    print("  OK:", errors[0])
    print("=== clave duplicada OK ===\n")


def test_ranges():
    """health > 0, vision >= 1, lifespan > 0."""
    print("=== rangos ===")
    cases = [
        (["creature X", "faction f", "health 0",   "vision 1", "lifespan 50"], "health"),
        (["creature X", "faction f", "health 10",  "vision 0", "lifespan 50"], "vision"),
        (["creature X", "faction f", "health 10",  "vision 1", "lifespan -5"], "lifespan"),
    ]
    for header, key in cases:
        errors = analyze_source(build(header))
        assert len(errors) == 1, errors
        assert key in str(errors[0]) and ">=" in str(errors[0]), errors[0]
        print("  OK:", errors[0])
    print("=== rangos OK ===\n")


def test_creature_name():
    """creature/faction deben ser nombre, no número."""
    print("=== creature/faction nombre ===")
    errors = analyze_source(build(["creature 80", "faction f", "health 10", "vision 1", "lifespan 50"]))
    assert len(errors) == 1 and "nombre" in str(errors[0]), errors
    print("  OK:", errors[0])

    errors = analyze_source(build(["creature X", "faction 7", "health 10", "vision 1", "lifespan 50"]))
    assert len(errors) == 1 and "faction" in str(errors[0]), errors
    print("  OK:", errors[0])
    print("=== creature/faction nombre OK ===\n")


def test_number_expected():
    """health/vision/lifespan deben ser número (no un nombre)."""
    print("=== número esperado ===")
    errors = analyze_source(build(["creature X", "faction f", "health abc", "vision 1", "lifespan 50"]))
    assert len(errors) == 1 and "número" in str(errors[0]), errors
    print("  OK:", errors[0])
    print("=== número esperado OK ===\n")


def test_quoted_string():
    """Un valor entre comillas se acepta como nombre (sin las comillas)."""
    print("=== valor entre comillas ===")
    header = ['creature X', 'faction "isengard"', "health 10", "vision 1", "lifespan 50"]
    errors = analyze_source(build(header))
    assert errors == [], errors
    print("  OK, aceptado como nombre")
    print("=== valor entre comillas OK ===\n")


def test_quoted_number_rejected_for_numeric_header():
    """Un número entre comillas no es un literal entero válido en la cabecera."""
    header = ['creature X', "faction f", 'health "10"', "vision 1", "lifespan 50"]
    errors = analyze_source(build(header))
    assert len(errors) == 1, errors
    assert "número" in str(errors[0]) and "health" in str(errors[0])
    print("  OK, rechazado:", errors[0])


def test_via_compiler():
    """compile_species lanza SemanticErrors con TODOS los fallos juntos."""
    print("=== vía compile_species ===")
    src = build(["creature X", "health 0"])  # faltan faction, vision, lifespan + rango
    try:
        compile_species(src, "x.ins")
        raise AssertionError("debía lanzar SemanticErrors")
    except SemanticErrors as e:
        assert len(e.errors) == 4, e.errors
        text = str(e)
        print(text)
    print("=== vía compile_species OK ===\n")


def test_valid_goto():
    """Saltos hacia adelante y hacia atrás a etiquetas existentes -> sin errores."""
    print("=== goto válido ===")
    body = "start:\ngoto fin\nfin:\nwait(1)\ngoto start\n"
    errors = analyze_source(build(VALID, body))
    assert errors == [], errors
    print("  OK, saltos válidos")
    print("=== goto válido OK ===\n")


def test_nonexistent_goto():
    """goto a una etiqueta que no existe -> error con línea y nombre."""
    print("=== goto inexistente ===")
    body = "start:\ngoto volar\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 1, errors
    assert "volar" in str(errors[0]) and "inexistente" in str(errors[0])
    assert "start" in str(errors[0])
    assert errors[0].line == 7  # 5 líneas de cabecera + 'start:' + el goto
    print("  OK:", errors[0])
    print("=== goto inexistente OK ===\n")


def test_nonexistent_if_goto():
    """if ... goto a una etiqueta que no existe -> error."""
    print("=== if-goto inexistente ===")
    body = "start:\nif health < 10 goto curar\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 1, errors
    assert "curar" in str(errors[0]), errors
    print("  OK:", errors[0])
    print("=== if-goto inexistente OK ===\n")


def test_multiple_broken_jumps():
    """Varios saltos rotos -> se acumulan todos."""
    print("=== varios saltos rotos ===")
    body = "start:\ngoto a\nif x > 0 goto b\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 2, errors
    text = " ".join(str(e) for e in errors)
    assert "'a'" in text and "'b'" in text, text
    print("  OK, 2 errores acumulados")
    print("=== varios saltos rotos OK ===\n")


def test_jumps_via_compiler():
    """compile_species junta un fallo de cabecera y un goto roto."""
    print("=== saltos vía compile_species ===")
    header = ["creature X", "faction f", "health 10", "vision 1"]  # falta lifespan
    src = build(header, "start:\ngoto nope\n")
    try:
        compile_species(src, "x.ins")
        raise AssertionError("debía lanzar SemanticErrors")
    except SemanticErrors as e:
        assert len(e.errors) == 2, e.errors
        print(str(e))
    print("=== saltos vía compile_species OK ===\n")


def test_variable_assignment():
    """Asignar a una variable propia (nueva) está permitido."""
    print("=== asignación a variable ===")
    body = "start:\nhome_x = 5\ngoto start\n"
    errors = analyze_source(build(VALID, body))
    assert errors == [], errors
    print("  OK, variable propia permitida")
    print("=== asignación a variable OK ===\n")


def test_perception_assignment():
    """Asignar a una percepción -> error."""
    print("=== asignación a percepción ===")
    body = "start:\nhealth = 5\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 1, errors
    assert "percepción" in str(errors[0]) and "health" in str(errors[0])
    assert errors[0].line == 7  # 5 de cabecera + 'start:' + la asignación
    print("  OK:", errors[0])
    print("=== asignación a percepción OK ===\n")


def test_constant_assignment():
    """Asignar a una constante -> error."""
    print("=== asignación a constante ===")
    body = "start:\nGROUND = 1\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 1, errors
    assert "constante" in str(errors[0]) and "GROUND" in str(errors[0])
    print("  OK:", errors[0])
    print("=== asignación a constante OK ===\n")


def test_accumulated_assignments():
    """Varias asignaciones prohibidas -> se acumulan."""
    print("=== asignaciones acumuladas ===")
    body = "start:\nhealth = 5\nenemy_dist = 0\nGROUND = 1\n"
    errors = analyze_source(build(VALID, body))
    assert len(errors) == 3, errors
    print("  OK, 3 errores acumulados")
    print("=== asignaciones acumuladas OK ===\n")


def test_action_name_assignment_allowed():
    """La spec solo prohíbe percepciones y constantes: 'move = 5' se permite."""
    print("=== asignación a nombre de acción ===")
    body = "start:\nmove = 5\n"
    errors = analyze_source(build(VALID, body))
    assert errors == [], errors
    print("  OK, permitido (fiel a la spec)")
    print("=== asignación a nombre de acción OK ===\n")


def test_assignment_via_compiler():
    """compile_species junta un fallo de cabecera y una asignación prohibida."""
    print("=== asignación vía compile_species ===")
    header = ["creature X", "faction f", "health 10", "vision 1"]  # falta lifespan
    src = build(header, "start:\nhealth = 3\n")
    try:
        compile_species(src, "x.ins")
        raise AssertionError("debía lanzar SemanticErrors")
    except SemanticErrors as e:
        assert len(e.errors) == 2, e.errors
        print(str(e))
    print("=== asignación vía compile_species OK ===\n")


def test_valid_calls():
    """Acciones y funciones correctas -> 0 errores."""
    print("=== llamadas válidas ===")
    body = ('start:\n'
            'move(1, 0, 1)\n'
            'say("hi")\n'
            'wait(1)\n'
            'if see(x + 1, y) == GROUND goto start\n')
    errors = analyze_source(build(VALID, body))
    assert errors == [], errors
    print("  OK, acciones y funciones válidas")
    print("=== llamadas válidas OK ===\n")


def test_unknown_action():
    """Acción que no existe -> error."""
    print("=== acción desconocida ===")
    errors = analyze_source(build(VALID, "start:\nvolar(1)\n"))
    assert len(errors) == 1, errors
    assert "desconocida" in str(errors[0]) and "volar" in str(errors[0])
    assert errors[0].line == 7  # 5 de cabecera + 'start:' + la acción
    print("  OK:", errors[0])
    print("=== acción desconocida OK ===\n")


def test_action_arity():
    """Acción con aridad distinta -> error."""
    print("=== aridad de acción ===")
    errors = analyze_source(build(VALID, "start:\nmove(1, 2)\n"))
    assert len(errors) == 1, errors
    assert "move" in str(errors[0]) and "3" in str(errors[0]) and "2" in str(errors[0])
    print("  OK:", errors[0])
    print("=== aridad de acción OK ===\n")


def test_unknown_function():
    """Función que no existe dentro de una expresión -> error."""
    print("=== función desconocida ===")
    errors = analyze_source(build(VALID, "start:\nif foo(1) goto start\n"))
    assert len(errors) == 1, errors
    assert "desconocida" in str(errors[0]) and "foo" in str(errors[0])
    print("  OK:", errors[0])
    print("=== función desconocida OK ===\n")


def test_function_arity():
    """Función con aridad distinta -> error."""
    print("=== aridad de función ===")
    errors = analyze_source(build(VALID, "start:\nif see(1) goto start\n"))
    assert len(errors) == 1, errors
    assert "see" in str(errors[0]) and "2" in str(errors[0]) and "1" in str(errors[0])
    print("  OK:", errors[0])
    print("=== aridad de función OK ===\n")


def test_category_crossing():
    """Mensajes cruzados cuando se usa una función como acción o viceversa."""
    print("=== cruce de categorías ===")
    errors = analyze_source(build(VALID, "start:\nsee(1, 2)\n"))
    assert len(errors) == 1 and "función" in str(errors[0]), errors
    print("  OK:", errors[0])

    errors = analyze_source(build(VALID, "start:\nif move(1, 2, 3) goto start\n"))
    assert len(errors) == 1 and "acción" in str(errors[0]), errors
    print("  OK:", errors[0])
    print("=== cruce de categorías OK ===\n")


def test_recursion_args():
    """Una función anidada en los argumentos de una acción se valida."""
    print("=== recursión en argumentos ===")
    errors = analyze_source(build(VALID, "start:\nmove(see(x, y), 0, 1)\n"))
    assert errors == [], errors
    print("  OK, see() dentro de move() validada")
    print("=== recursión en argumentos OK ===\n")


def test_accumulated_calls():
    """Varios fallos de llamadas -> se acumulan."""
    print("=== llamadas acumuladas ===")
    errors = analyze_source(build(VALID, "start:\nvolar(1)\nmove(1, 2)\n"))
    assert len(errors) == 2, errors
    print("  OK, 2 errores acumulados")
    print("=== llamadas acumuladas OK ===\n")


def test_calls_via_compiler():
    """compile_species junta fallos de cabecera y de llamadas."""
    print("=== llamadas vía compile_species ===")
    header = ["creature X", "faction f", "health 10", "vision 1"]  # falta lifespan
    src = build(header, "start:\nvolar(1)\n")
    try:
        compile_species(src, "x.ins")
        raise AssertionError("debía lanzar SemanticErrors")
    except SemanticErrors as e:
        assert len(e.errors) == 2, e.errors
        print(str(e))
    print("=== llamadas vía compile_species OK ===\n")


def main():
    test_valid_header()
    test_missing_one()
    test_missing_several()
    test_unknown_key()
    test_duplicate_key()
    test_ranges()
    test_creature_name()
    test_number_expected()
    test_quoted_string()
    test_quoted_number_rejected_for_numeric_header()
    test_via_compiler()
    test_valid_goto()
    test_nonexistent_goto()
    test_nonexistent_if_goto()
    test_multiple_broken_jumps()
    test_jumps_via_compiler()
    test_variable_assignment()
    test_perception_assignment()
    test_constant_assignment()
    test_accumulated_assignments()
    test_action_name_assignment_allowed()
    test_assignment_via_compiler()
    test_valid_calls()
    test_unknown_action()
    test_action_arity()
    test_unknown_function()
    test_function_arity()
    test_category_crossing()
    test_recursion_args()
    test_accumulated_calls()
    test_calls_via_compiler()
    print("TODOS LOS TESTS DE SEMÁNTICA OK")


if __name__ == "__main__":
    main()
