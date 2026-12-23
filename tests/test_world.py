# world/test_world.py
"""Tests del simulador: terreno, acciones, percepciones y rondas."""

from lang.compiler import compile_species
from lang.catalog import CONSTANTS
from loaders.map_loader import MapDef
from loaders.object_loader import ObjectDef
from loaders.terrain_loader import TerrainDef

from world.world import World


def compile_creature(body="", **header_overrides):
    """Compila un .ins de prueba con cabecera por defecto (fusiona kwargs)."""
    header = {"creature": "Uruk", "faction": "isengard", "health": 10,
           "vision": 3, "lifespan": 100}
    header.update(header_overrides)
    src = "".join(f"{k} {v}\n" for k, v in header.items()) + "start:\n" + body
    return compile_species(src, "t.ins")


# --------------------------------------------------------------------------
# Población y terreno
# --------------------------------------------------------------------------

def test_birth():
    """add_creature y free_cells: la ocupada desaparece de las libres."""
    print("=== nacimiento ===")
    w = World(10, 10)
    c = w.add_creature(compile_creature(), 5, 5)
    assert (c.x, c.y) == (5, 5) and c.health == 10 and c.alive
    free = w.free_cells()
    assert (5, 5) not in free and (6, 5) in free
    assert len(free) == 99, len(free)
    print("  OK, criatura nacida y casilla ocupada fuera de libres")
    print("=== nacimiento OK ===\n")


def test_move():
    """move se para en roca, en el borde y contra otra criatura."""
    print("=== move ===")
    w = World(10, 10)
    c = w.add_creature(compile_creature(), 5, 5)
    w.terrain.add_rock(7, 5)
    w.move(c, 1, 0, 5)
    assert (c.x, c.y) == (6, 5), (c.x, c.y)          # roca en 7,5
    w.move(c, -1, 0, 99)
    assert (c.x, c.y) == (0, 5), (c.x, c.y)          # borde: fuera es roca
    other = w.add_creature(compile_creature(), 2, 5)
    w.move(c, 1, 0, 5)
    assert (c.x, c.y) == (1, 5), (c.x, c.y)          # otra criatura
    assert (other.x, other.y) == (2, 5)
    print("  OK, roca, borde y criatura detienen el avance")
    print("=== move OK ===\n")


# --------------------------------------------------------------------------
# Acciones de combate
# --------------------------------------------------------------------------

def test_attack():
    """attack daña, mata, falla al aire y en (0,0) golpea la casilla propia."""
    print("=== attack ===")
    w = World(10, 10)
    a = w.add_creature(compile_creature(), 5, 5)
    b = w.add_creature(compile_creature(creature="Orc", faction="mordor"), 6, 5)
    w.attack(a, 1, 0, 4)
    assert b.health == 6 and b.alive, b.health
    w.attack(a, 1, 0, 100)
    assert not b.alive and "ataque" in b.death_reason
    assert b.health == 0
    other_creature = w.add_creature(compile_creature(), 5, 7)
    w.attack(other_creature, 1, 0, 5)                          # golpe al aire
    assert other_creature.health == 10
    w.attack(a, 0, 0, 3)                             # (0,0) = daña el terreno bajo la criatura, no a la criatura
    assert a.health == 10, a.health                  # la propia criatura no se daña a sí misma
    print("  OK, daña, mata, falla al aire y (0,0) es la casilla propia")
    print("=== attack OK ===\n")


def test_consume():
    """consume daña como attack y cura al atacante con clamp a max."""
    print("=== consume ===")
    w = World(10, 10)
    a = w.add_creature(compile_creature(), 5, 5)
    b = w.add_creature(compile_creature(creature="Orc", faction="mordor"), 6, 5)
    a.health = 7
    w.consume(a, 1, 0, 4, 99)
    assert b.health == 6, b.health
    assert a.health == 106, a.health                  # sin tope: 7 + 99
    a.health = 7
    w.consume(a, 0, 1, 5, 1)                         # golpe al aire: solo cura
    assert a.health == 8, a.health
    print("  OK, daña al objetivo y cura sin tope")
    print("=== consume OK ===\n")


def test_reproduce():
    """reproduce: la madre debe tener más vida que `health`, la pierde y la cría nace con `health`."""
    print("=== reproduce ===")
    w = World(10, 10)
    parent = w.add_creature(compile_creature(), 5, 5)  # health 10
    w.reproduce(parent, 1, 0, 5)               # 10 > 5: nace, padre baja a 5
    assert len(w.creatures) == 2, len(w.creatures)
    child = w.creature_at(6, 5)
    assert child is not None and child is not parent
    assert child.health == 5                   # nace con health, sin tope
    assert child.age == 0
    assert child.execution is not parent.execution
    assert child.execution.program is parent.execution.program  # mismo .ins
    assert parent.health == 5                  # la madre perdió 5
    w.reproduce(parent, 1, 0, 5)               # 5 <= 5: aborto natural (casilla ocupada también)
    assert len(w.creatures) == 2, len(w.creatures)
    w.terrain.add_rock(5, 6)
    w.reproduce(parent, 0, 1, 5)               # casilla de roca
    assert len(w.creatures) == 2, len(w.creatures)
    print("  OK, nace con health, madre pierde vida, no nace en ocupada o roca")
    print("=== reproduce OK ===\n")


# --------------------------------------------------------------------------
# Terreno y objetos: reservas, regeneración y desaparición (spec 3.1/3.4)
# --------------------------------------------------------------------------

def test_terrain_and_object_reserves_are_separate():
    """Golpear un objeto gasta su reserva, no la del terreno debajo."""
    grass = TerrainDef("Grass", ".", 100, 2)
    rock = ObjectDef("Rock", "#", 10)
    w = World(5, 5, terrain_defs={".": grass}, object_defs={"#": rock})
    c = w.add_creature(compile_creature(body="wait(1)\n"), 0, 0)
    w.terrain.add_rock(1, 1)
    assert w.terrain.terrain_reserve_at(1, 1) == 100
    assert w.terrain.object_reserve_at(1, 1) == 10

    w.attack(c, 1, 1, 4)
    assert w.terrain.object_reserve_at(1, 1) == 6
    assert w.terrain.terrain_reserve_at(1, 1) == 100
    assert w.terrain.object_at(1, 1) == "#"

    w.attack(c, 1, 1, 6)                  # reserva del objeto llega a 0
    assert w.terrain.object_reserve_at(1, 1) == 0
    assert w.terrain.object_at(1, 1) == "#"   # desaparece al final del tick
    w.run_round()
    assert w.terrain.object_at(1, 1) is None
    assert w.terrain.terrain_name_at(1, 1) == "Grass"
    assert w.terrain.terrain_reserve_at(1, 1) == 100


def test_terrain_regen_caps_at_resource_max():
    """El terreno recupera su regen por tick sin pasar de resource_max."""
    grass = TerrainDef("Grass", ".", 100, 2)
    w = World(2, 2, terrain_defs={".": grass})
    c = w.add_creature(compile_creature(body="wait(1)\n"), 0, 0)
    w.attack(c, 0, 0, 10)                 # (0,0) = terreno bajo la criatura
    assert w.terrain.terrain_reserve_at(0, 0) == 90
    w.run_round()
    assert w.terrain.terrain_reserve_at(0, 0) == 92
    w.terrain.set_reserve(0, 0, 99)
    w.run_round()
    assert w.terrain.terrain_reserve_at(0, 0) == 100


def test_objects_do_not_regenerate():
    """Un objeto dañado conserva su reserva (no tiene regen)."""
    grass = TerrainDef("Grass", ".", 100, 2)
    rock = ObjectDef("Rock", "#", 10)
    w = World(3, 3, terrain_defs={".": grass}, object_defs={"#": rock})
    c = w.add_creature(compile_creature(body="wait(1)\n"), 0, 0)
    w.terrain.add_rock(1, 0)
    w.attack(c, 1, 0, 4)
    w.run_round()
    assert w.terrain.object_reserve_at(1, 0) == 6


def test_map_object_sits_over_first_declared_terrain():
    """Un objeto en el mapa usa el primer terreno declarado como suelo."""
    grass = TerrainDef("Grass", "G", 50, 1)
    rock = ObjectDef("Rock", "#", 10)
    m = MapDef("Test", 2, 1, ["#G"])
    w = World(map_def=m, terrain_defs={"G": grass}, object_defs={"#": rock})
    assert w.terrain.terrain_name_at(0, 0) == "Grass"
    assert w.terrain.terrain_reserve_at(0, 0) == 50
    assert w.terrain.object_name_at(0, 0) == "Rock"
    assert w.terrain.object_reserve_at(0, 0) == 10
    assert w.terrain.terrain_name_at(1, 0) == "Grass"


# --------------------------------------------------------------------------
# Rondas: edad, vejez, ictus
# --------------------------------------------------------------------------

def test_old_age():
    """age +1 por ronda; al llegar a lifespan muere de vejez."""
    print("=== vejez ===")
    w = World(10, 10)
    c = w.add_creature(compile_creature(lifespan=2), 5, 5)
    w.run_round()
    assert c.alive and c.age == 1, c.age
    w.run_round()
    assert not c.alive and c.death_reason == "vejez"
    assert c.age == 2, c.age
    print("  OK, vive lifespan rondas y muere de vejez")
    print("=== vejez OK ===\n")


def test_end_of_tick_after_all_turns():
    """La vida/edad se descuentan tras todos los turnos: A sigue viva cuando B actúa."""
    w = World(10, 10)
    a = w.add_creature(compile_creature(health=1), 0, 0)
    b = w.add_creature(compile_creature(creature="B", body='say(total_allies)\nwait(1)\n'), 5, 5)
    w.random.shuffle = lambda seq: None    # orden fijo: A primero, B después
    w.run_round()
    # B vio a A viva durante su turno; al final del tick A muere por agotamiento
    assert ("dice", 0, "B", 1) in w.log, w.log
    assert not a.alive and a.death_reason == "agotamiento"
    assert b.alive and b.health == 9 and b.age == 1


def test_dead_creature_does_not_act():
    """Si una criatura muere antes de su turno, no ejecuta su programa."""
    w = World(10, 10)
    killer = w.add_creature(
        compile_creature(creature="K", body="attack(1, 0, 50)\nwait(1)\n"), 0, 0
    )
    victim = w.add_creature(
        compile_creature(creature="V", faction="otra", health=1, body='say("actuó")\nwait(1)\n'),
        1, 0,
    )
    w.random.shuffle = lambda seq: None    # orden fijo: K primero, V después
    w.run_round()
    assert not victim.alive and "ataque de K" in victim.death_reason
    assert not any(e[0] == "dice" and e[2] == "V" for e in w.log), w.log
    assert killer.alive


def test_newborn_first_turn_is_next_tick():
    """Spec 2.7.8: la cría no actúa ni recibe cierre de tick hasta el tick siguiente."""
    w = World(10, 10)
    mother = w.add_creature(
        compile_creature(health=10, body="reproduce(1, 0, 5)\nwait(1)\n"), 5, 5
    )
    w.run_round()
    daughter = w.creature_at(6, 5)
    assert daughter is not None and daughter is not mother
    assert mother.health == 4 and mother.age == 1
    # Nace con la vida pedida, edad 0, y no envejece en su tick de nacimiento
    assert daughter.health == 5 and daughter.age == 0

    # En el tick siguiente actúa por primera vez y recién entonces recibe el cierre
    w.run_round()
    assert daughter.alive
    assert daughter.health == 4 and daughter.age == 1
    assert mother.health == 3 and mother.age == 2



def test_nonpositive_quantities_are_logical():
    """Cantidades no positivas: sin curar daño negativo, sin curar al atacante
    con heal negativo, sin reproducción inviable y sin aumentar reservas."""
    w = World(6, 6)
    parent = w.add_creature(compile_creature(health=10), 2, 2)
    target = w.add_creature(compile_creature(health=10), 3, 2)
    w.terrain.set_reserve(2, 2, 50)

    w.attack(parent, 1, 0, -5)
    w.consume(parent, 1, 0, -5, -5)
    assert target.health == 10 and parent.health == 10

    w.attack(parent, 0, 0, -5)
    w.consume(parent, 0, 0, -5, -5)
    assert w.terrain.terrain_reserve_at(2, 2) == 50
    assert parent.health == 10

    w.move(parent, 1, 0, -3)
    assert (parent.x, parent.y) == (2, 2)

    before = len(w.creatures)
    w.reproduce(parent, 0, 1, 0)
    w.reproduce(parent, 0, 1, -5)
    assert len(w.creatures) == before
    assert parent.health == 10


def test_from_map_def_without_definitions_uses_base_fallback():
    """from_map_def acepta None y usa Grass/Rock base para '.' y '#'."""
    from world.terrain import Terrain

    map_def = MapDef("Base", 2, 1, ["#."])
    terrain = Terrain.from_map_def(map_def, None, None)
    assert terrain.terrain_name_at(0, 0) == "Grass"
    assert terrain.object_name_at(0, 0) == "Rock"
    assert terrain.terrain_name_at(1, 0) == "Grass"
    assert terrain.object_at(1, 0) is None
    assert terrain.terrain_reserve_at(0, 0) == 100
    assert terrain.object_reserve_at(0, 0) == 100


def test_world_log_trimming_and_incremental_reader():
    """El log está acotado pero los consumidores pueden leer por índice absoluto."""
    w = World(5, 5, max_log_entries=2)
    c = w.add_creature(compile_creature(), 1, 1)
    for value in range(4):
        w.say(c, value)
    assert len(w.log) == 2
    assert w.log_start == 2
    assert w.log_count == 4
    entries, new_index = w.log_entries_since(0)
    assert [e[3] for e in entries] == [2, 3]
    assert new_index == 4
    entries, new_index = w.log_entries_since(3)
    assert [e[3] for e in entries] == [3] and new_index == 4
    entries, new_index = w.log_entries_since(4)
    assert entries == [] and new_index == 4


def test_ictus():
    """Un RuntimeFault mata al bicho con reason 'ictus' y va al log."""
    print("=== ictus ===")
    w = World(10, 10)
    c = w.add_creature(compile_creature("z = 1 / 0\n"), 5, 5)
    w.run_round()
    assert not c.alive, "debía morir de ictus"
    assert "ictus" in c.death_reason and "cero" in c.death_reason
    assert any(e[0] == "muerte" for e in w.log), w.log
    print("  OK:", c.death_reason)
    print("=== ictus OK ===\n")


def test_e2e_rounds():
    """Especie que camina al este cada ronda y muere a los 3 ticks."""
    print("=== e2e en rondas ===")
    w = World(10, 10, seed=1)
    c = w.add_creature(compile_creature("move(1, 0, 1)\ngoto start\n", lifespan=3), 0, 0)
    w.run_round()
    assert (c.x, c.y) == (1, 0) and c.age == 1, (c.x, c.age)
    w.run_round()
    assert (c.x, c.y) == (2, 0)
    w.run_round()
    assert (c.x, c.y) == (3, 0) and not c.alive
    assert c.death_reason == "vejez"
    assert w.run_round() == []                       # mundo vacío
    assert w.tick == 4, w.tick
    print("  OK, caminó 3 casillas, murió de vejez y el mundo quedó vacío")
    print("=== e2e en rondas OK ===\n")


def test_log_say():
    """say no toca el mundo pero queda en el log con su tick."""
    print("=== log de say ===")
    w = World(10, 10)
    w.add_creature(compile_creature('say("hola")\nwait(1)\n'), 5, 5)
    w.run_round()
    assert ("dice", 0, "Uruk", "hola") in w.log, w.log
    print("  OK:", ("dice", 0, "Uruk", "hola"))
    print("=== log de say OK ===\n")


# --------------------------------------------------------------------------
# Percepciones
# --------------------------------------------------------------------------

def test_perceptions():
    """El snapshot rellena yo/mundo y se congela hasta el siguiente turno."""
    print("=== percepciones ===")
    w = World(10, 10, seed=42)
    a = w.add_creature(compile_creature(vision=2), 5, 5)
    w.add_creature(compile_creature(), 9, 9)                              # aliada
    w.add_creature(compile_creature(creature="Orc", faction="mordor"), 6, 5)
    w.terrain.set_reserve(5, 5, 7)
    w.update_perceptions(a)
    p = a.perceptions
    assert p["health"] == 10 and p["age"] == 0 and p["lifespan"] == 100
    assert p["species"] == "Uruk" and p["faction"] == "isengard"
    assert (p["x"], p["y"]) == (5, 5) and p["vision"] == 2
    assert p["terrain_here"] == "Grass" and p["reserve_here"] == 7
    assert p["width"] == 10 and p["height"] == 10 and p["tick"] == 0
    assert p["total_creatures"] == 2                 # excluye a 'a'
    assert p["total_allies"] == 1 and p["total_enemies"] == 1  # excluye a 'a'
    assert 0 <= w.perception(a, "random") <= 99
    a.health = 4
    assert w.perception(a, "health") == 10        # congelado hasta el turno
    print("  OK, snapshot completo y congelado")
    print("=== percepciones OK ===\n")


def test_random_is_fresh_on_each_read():
    """Cada lectura de random consume un valor nuevo del RNG (spec 2.6)."""
    w = World(10, 10)
    w.add_creature(
        compile_creature(body="a = random\nb = random\nsay(a)\nsay(b)\nwait(1)\n"),
        5, 5,
    )

    class FakeRandom:
        def __init__(self):
            self.value = 0

        def randint(self, lo, hi):
            assert (lo, hi) == (0, 99)
            self.value += 1
            return self.value

        def shuffle(self, seq):
            pass

    w.random = FakeRandom()
    w.run_round()
    assert ("dice", 0, "Uruk", 1) in w.log, w.log
    assert ("dice", 0, "Uruk", 2) in w.log, w.log


def test_near():
    """Conteos y dist/dx/dy en el radio; -1/0/0 cuando no hay nadie."""
    print("=== percepciones cerca ===")
    w = World(10, 10)
    a = w.add_creature(compile_creature(vision=3), 5, 5)
    w.add_creature(compile_creature(creature="Orc", faction="mordor"), 8, 5)   # dist 3
    w.add_creature(compile_creature(creature="Orc2", faction="mordor"), 5, 9)  # dist 4
    w.terrain.add_rock(6, 6)
    w.update_perceptions(a)
    p = a.perceptions
    assert p["enemies_near"] == 1, p["enemies_near"]      # el de dist 4 no cuenta
    assert (p["enemy_dist"], p["enemy_dx"], p["enemy_dy"]) == (3, 1, 0)
    assert p["objects_near"] == 1, p["objects_near"]
    assert (p["object_dist"], p["object_dx"], p["object_dy"]) == (1, 1, 1)
    assert p["allies_near"] == 0
    assert (p["ally_dist"], p["ally_dx"], p["ally_dy"]) == (-1, 0, 0)

    world_only = World(10, 10)
    creature = world_only.add_creature(compile_creature(vision=3), 5, 5)
    world_only.update_perceptions(creature)
    assert world_only.perception(creature, "enemy_dist") == -1
    assert world_only.perception(creature, "object_dist") == -1
    assert world_only.perception(creature, "enemies_near") == 0
    assert world_only.perception(creature, "objects_near") == 0
    print("  OK, radio cuadrado y ausentes con dist -1")
    print("=== percepciones cerca OK ===\n")


# --------------------------------------------------------------------------
# see / name / roar
# --------------------------------------------------------------------------

def test_see_name():
    """see/name con coords absolutas, prioridad y el borde como roca."""
    print("=== see y name ===")
    w = World(10, 10)
    a = w.add_creature(compile_creature(vision=3), 5, 5)
    w.add_creature(compile_creature(), 4, 5)                            # aliada
    w.add_creature(compile_creature(creature="Orc", faction="mordor"), 7, 5)
    w.terrain.add_rock(6, 7)
    assert w.see(a, 4, 5) == CONSTANTS["ALLY"]
    assert w.see(a, 7, 5) == CONSTANTS["ENEMY"]
    assert w.see(a, 6, 7) == CONSTANTS["OBJECT"]   # Chebyshev 2 <= 3
    assert w.see(a, 5, 6) == CONSTANTS["GROUND"]
    assert w.see(a, 5, 5) == CONSTANTS["ALLY"]    # la casilla propia: ALLY
    assert w.name_at(a, 5, 5) == "Uruk"           # nombre de la propia especie
    assert w.name_at(a, 7, 5) == "Orc"
    assert w.name_at(a, 6, 7) == "Rock"           # base Rock por defecto
    assert w.name_at(a, 5, 6) == "Grass"          # base Grass por defecto
    assert w.see(a, 5, 9) == CONSTANTS["NONE"]     # dist 4 > vision 3
    assert w.name_at(a, 5, 9) == ""
    edge_creature = w.add_creature(compile_creature(vision=3), 1, 5)
    assert w.see(edge_creature, -1, 5) == CONSTANTS["OBJECT"]  # fuera del mapa = muro
    assert w.name_at(edge_creature, -1, 5) == ""           # fuera del mapa: texto vacío (spec)
    print("  OK, ALLY/ENEMY/OBJECT/GROUND, radio y borde-roca")
    print("=== see y name OK ===\n")


def test_roar():
    """Roar lo oyen quienes están en el radio, solo el tick siguiente (tick anterior)."""
    print("=== roar ===")
    w = World(10, 10)
    a = w.add_creature(compile_creature(vision=3), 5, 5)
    listener = w.add_creature(compile_creature(), 7, 5)        # dist 2: oye
    far = w.add_creature(compile_creature(), 9, 9)       # dist 4: no oye
    w.roar(a, 7)                                   # rugido en tick 0
    w.tick += 1                                    # ahora en tick 1: el rugido es del tick anterior
    w.update_perceptions(listener)
    assert w.perception(listener, "roars_near") == 1
    assert w.perception(listener, "last_roar") == "7"
    w.update_perceptions(far)
    assert w.perception(far, "roars_near") == 0
    assert w.perception(far, "last_roar") == ""
    # al pasar a tick 2, el rugido de tick 0 ya no es del "tick anterior"
    w.run_round()                                  # tick 1 -> 2, rugido caduca
    w.update_perceptions(listener)
    assert w.perception(listener, "roars_near") == 0
    print("  OK, oído en el radio el tick siguiente, no fuera, caduca al siguiente")
    print("=== roar OK ===\n")



def test_base_grass_and_rock_always_work():
    """Base Grass (. 100 2) y Rock (# 100) existen sin cargar archivos."""
    w = World(3, 3)
    assert w.terrain.terrain_name_at(0, 0) == "Grass"
    assert w.terrain.terrain_reserve_at(0, 0) == 100
    w.terrain.set_reserve(0, 0, 90)
    w.run_round()
    assert w.terrain.terrain_reserve_at(0, 0) == 92  # regen 2
    w.terrain.add_rock(1, 1)
    assert w.terrain.object_name_at(1, 1) == "Rock"
    assert w.terrain.object_reserve_at(1, 1) == 100
    w.run_round()
    assert w.terrain.object_at(1, 1) == "#"          # no desaparece


def test_add_creature_validation():
    """add_creature rechaza fuera de mapa, objeto y casilla ocupada."""
    import pytest
    w = World(3, 3)
    sp = compile_creature()
    w.add_creature(sp, 1, 1)
    with pytest.raises(ValueError):
        w.add_creature(sp, 1, 1)       # ocupada
    with pytest.raises(ValueError):
        w.add_creature(sp, -1, 0)      # fuera
    with pytest.raises(ValueError):
        w.add_creature(sp, 3, 0)       # fuera
    w.terrain.add_rock(2, 2)
    with pytest.raises(ValueError):
        w.add_creature(sp, 2, 2)       # objeto


def test_dead_creatures_are_pruned_and_not_logged_twice():
    """Los muertos desaparecen al final del turno y kill es idempotente."""
    w = World(5, 5)
    c = w.add_creature(compile_creature(health=1, lifespan=100), 1, 1)
    w.run_round()
    assert not c.alive
    assert c not in w.creatures
    deaths = [e for e in w.log if e[0] == "muerte"]
    assert len(deaths) == 1
    w.kill(c, "otra vez")
    assert len([e for e in w.log if e[0] == "muerte"]) == 1


def test_ictus_log_includes_location():
    """El mensaje de ictus en log/death_reason incluye archivo y línea."""
    w = World(5, 5)
    c = w.add_creature(compile_creature("z = 1 / 0\n"), 1, 1)
    w.run_round()
    assert "t.ins:7" in c.death_reason, c.death_reason
    assert any(e[0] == "muerte" and "t.ins:7" in str(e[3]) for e in w.log)


def test_perception_unknown_raises():
    """Pedir una percepción inexistente ya no devuelve 0 en silencio."""
    import pytest
    from lang.errors import RuntimeFault
    w = World(2, 2)
    c = w.add_creature(compile_creature(), 0, 0)
    with pytest.raises(RuntimeFault):
        w.perception(c, "no_existe")


def test_move_zero_direction_is_noop():
    """move(0, 0, velocidad) no se queda iterando velocidad veces."""
    w = World(3, 3)
    c = w.add_creature(compile_creature(), 1, 1)
    w.move(c, 0, 0, 10_000_000)
    assert (c.x, c.y) == (1, 1)


def main():
    test_birth()
    test_move()
    test_attack()
    test_consume()
    test_reproduce()
    test_old_age()
    test_ictus()
    test_e2e_rounds()
    test_log_say()
    test_perceptions()
    test_near()
    test_see_name()
    test_roar()
    print("TODOS LOS TESTS DEL MUNDO OK")


if __name__ == "__main__":
    main()
