"""Mundo de la simulación: criaturas, percepciones y las 7 acciones.

Cumple el contrato que lang/interpreter.py y lang/actions.py ya exigen:

    update_perceptions(creature)   snapshot por turno (spec 2.7.2)
    perception(creature, name)     valor del snapshot
    see / name_at                  funciones reservadas (spec 2.6)
    move / attack / consume / reproduce / roar / say

El mundo no interpreta programas: llama a Interpreter.run_turn y captura
RuntimeFault (el bicho muere de un ictus y queda en el log).

El mundo puede construirse desde cero (terreno por defecto) o a partir de
cargadores de recursos (terrenos .te, objetos .ob, mapas .map) cargados con
loaders/.

Reglas fijadas en el diseño:
 - radio de visión cuadrado de Chebyshev, sin línea de visión;
 - roars_near = rugidos del tick anterior dentro del radio;
 - reproduce cuesta vida a la madre (debe tener más de `health`);
 - orden de turno = sorteo aleatorio cada tick;
 - al final de cada tick: -1 vida y +1 edad a cada viva.
"""

import random

from lang.catalog import CONSTANTS
from lang.errors import RuntimeFault
from lang.interpreter import CreatureExecution, Interpreter, Program
from world.creature import Creature
from world.terrain import Terrain


def _sign(value):
    """Signo direccional: -1, 0 o 1 (igual que las direcciones de move)."""
    return (value > 0) - (value < 0)


class World:
    def __init__(
        self,
        width=40,
        height=20,
        seed=None,
        terrain_defs=None,
        object_defs=None,
        map_def=None,
        max_log_entries=100_000,
    ):
        """Crea el mundo.

        Si se pasa `map_def` (un MapDef del map_loader), la rejilla se
        construye a partir de él. Si no, se crea una rejilla vacía de suelo
        por defecto ('.').
        """
        if map_def is not None:
            self.terrain = Terrain.from_map_def(
                map_def, terrain_defs or {}, object_defs or {}
            )
            self.width = map_def.width
            self.height = map_def.height
        else:
            self.terrain = Terrain(width, height, terrain_defs or {}, object_defs or {})
            self.width = width
            self.height = height
        self.tick = 0
        self.creatures = []
        self.roars = []
        self.log = []
        self.log_start = 0              # índice absoluto de self.log[0]
        self.log_limit = max_log_entries
        self.interpreter = Interpreter()
        self.random = random.Random(seed)
        self._programs = {}

    def _append_log(self, entry):
        """Añade un evento al log con tope opcional de memoria."""
        self.log.append(entry)
        limit = self.log_limit
        if limit is not None and len(self.log) > max(0, limit):
            excess = len(self.log) - max(0, limit)
            del self.log[:excess]
            self.log_start += excess

    @property
    def log_count(self):
        """Número total absoluto de eventos registrados alguna vez."""
        return self.log_start + len(self.log)

    def log_entries_since(self, index):
        """Devuelve (eventos_nuevos, nuevo_indice_absoluto) desde `index`."""
        total = self.log_start + len(self.log)
        if index is None:
            index = 0
        if index < self.log_start:
            index = self.log_start
        if index > total:
            return [], index
        offset = index - self.log_start
        return self.log[offset:], total

    @classmethod
    def from_loaders(cls, map_def, terrain_defs, object_defs, seed=None):
        """Crea un mundo a partir de un MapDef y diccionarios de definiciones
        de terreno y objeto (cargados con loaders/)."""
        return cls(
            terrain_defs=terrain_defs,
            object_defs=object_defs,
            map_def=map_def,
            seed=seed,
        )

    # ------------------------------------------------------------------
    # Población
    # ------------------------------------------------------------------

    def _program_of(self, species_def):
        """El Program se plana una vez por especie y lo comparten sus crías."""
        key = id(species_def)
        if key not in self._programs:
            self._programs[key] = Program.from_species(species_def)
        return self._programs[key]

    def can_place(self, x, y):
        """¿Se puede colocar una criatura en (x, y)? Terreno pisable y libre."""
        return self.terrain.is_walkable(x, y) and self.creature_at(x, y) is None

    def add_creature(self, species_def, x, y):
        """Nace una criatura de `species_def` (SpeciesDef) en (x, y).

        Valida límites, transitabilidad y ocupación (spec 3 y 4.2): lanza
        ValueError si la casilla no es válida.
        """
        if not self.can_place(x, y):
            raise ValueError(
                f"no se puede colocar una criatura en ({x}, {y}): "
                "fuera del mapa, sobre un objeto o casilla ocupada"
            )
        creature = Creature(
            species_def,
            CreatureExecution(self._program_of(species_def)),
            x,
            y,
        )
        self.creatures.append(creature)
        return creature

    def remove_creature(self, creature):
        """Quita una criatura viva del mundo (p.ej. durante la preparación)."""
        if creature in self.creatures:
            self.creatures.remove(creature)
            creature.alive = False
            creature.death_reason = "retirada"
            return True
        return False

    def free_cells(self):
        """Casillas transitables sin criatura viva."""
        occupied = {(c.x, c.y) for c in self.creatures if c.alive}
        return [
            (x, y)
            for y in range(self.terrain.height)
            for x in range(self.terrain.width)
            if self.terrain.is_walkable(x, y) and (x, y) not in occupied
        ]

    def creature_at(self, x, y):
        """Criatura viva que ocupa (x, y), o None."""
        for creature in self.creatures:
            if creature.alive and creature.x == x and creature.y == y:
                return creature
        return None

    def kill(self, creature, reason):
        if not creature.alive:
            return
        creature.kill(reason)
        self._append_log(("muerte", self.tick, creature.species, reason))

    # ------------------------------------------------------------------
    # Rondas
    # ------------------------------------------------------------------

    def run_round(self):
        """Una ronda: cada criatura viva hace su turno, en orden sorteado al azar.

        Al cerrar la ronda (después de todos los turnos) toda criatura viva
        pierde 1 de vida y gana 1 de edad; mueren las agotadas o viejas.
        Avanzan el tick y caducan los rugidos viejos.
        Devuelve la lista de criaturas vivas.
        """
        living = [c for c in self.creatures if c.alive]
        self.random.shuffle(living)  # spec 2.7.1: orden aleatorio cada tick
        for creature in living:
            if not creature.alive:  # pudo morir antes de su turno
                continue
            try:
                self.interpreter.run_turn(creature, self)
            except RuntimeFault as fault:
                self.kill(creature, f"ictus: {fault}")

        for creature in self.creatures:
            # Spec 2.7.8: una recién nacida tiene su primer turno el tick
            # siguiente, así que no recibe el cierre de su tick de nacimiento.
            if creature.alive and creature.born_tick != self.tick:
                creature.age += 1
                creature.health -= 1
        for creature in self.creatures:
            if not creature.alive:
                continue
            if creature.health <= 0:
                creature.health = 0
                self.kill(creature, "agotamiento")
            if creature.alive and creature.age >= creature.lifespan:
                self.kill(creature, "vejez")

        # Spec 3.4: los muertos desaparecen del mapa (además de quedar en el log).
        self.creatures = [c for c in self.creatures if c.alive]

        self.terrain.regen_all()
        self.terrain.remove_destroyed_objects()

        self.tick += 1
        self.roars = [r for r in self.roars if r[0] >= self.tick - 1]
        return [c for c in self.creatures if c.alive]

    # ------------------------------------------------------------------
    # Percepciones (spec 2.7.2)
    # ------------------------------------------------------------------

    @staticmethod
    def _distance(x1, y1, x2, y2):
        """Chebyshev: el radio de visión es un cuadrado."""
        return max(abs(x1 - x2), abs(y1 - y2))

    def _distance_to(self, creature, x, y):
        return self._distance(creature.x, creature.y, x, y)

    def _nearby_creatures(self, creature):
        return [
            other
            for other in self.creatures
            if other.alive
            and other is not creature
            and self._distance_to(creature, other.x, other.y) <= creature.vision
        ]

    def _rocks_in_vision(self, creature):
        """Casillas con un objeto dentro del radio de visión."""
        v = creature.vision
        return [
            (x, y)
            for y in range(creature.y - v, creature.y + v + 1)
            for x in range(creature.x - v, creature.x + v + 1)
            if self.terrain.object_at(x, y) is not None
        ]

    def _nearest(self, creature, points):
        """(dist, dx, dy) hacia el más cercano; (-1, 0, 0) si no hay ninguno."""
        best = None
        for px, py in points:
            dist = self._distance_to(creature, px, py)
            if best is None or dist < best[0]:
                best = (dist, _sign(px - creature.x), _sign(py - creature.y))
        return best if best is not None else (-1, 0, 0)

    def update_perceptions(self, creature):
        """Snapshot de TODAS las percepciones al empezar su turno."""
        near = self._nearby_creatures(creature)
        allies = [o for o in near if o.faction == creature.faction]
        enemies = [o for o in near if o.faction != creature.faction]
        rocks = self._rocks_in_vision(creature)

        enemy_dist, enemy_dx, enemy_dy = self._nearest(
            creature, [(c.x, c.y) for c in enemies]
        )
        ally_dist, ally_dx, ally_dy = self._nearest(
            creature, [(c.x, c.y) for c in allies]
        )
        object_dist, object_dx, object_dy = self._nearest(creature, rocks)

        heard = [
            r
            for r in self.roars
            if r[0] == self.tick - 1
            and self._distance_to(creature, r[1], r[2]) <= creature.vision
        ]

        creature.perceptions = {
            # yo (percepciones de la especie)
            "health": creature.health,
            "age": creature.age,
            "lifespan": creature.lifespan,
            "vision": creature.vision,
            "species": creature.species,
            "faction": creature.faction,
            "x": creature.x,
            "y": creature.y,
            "terrain_here": self.terrain.terrain_name_at(creature.x, creature.y),
            "reserve_here": self.terrain.reserve_at(creature.x, creature.y),
            # mundo
            "width": self.terrain.width,
            "height": self.terrain.height,
            "tick": self.tick,
            "total_creatures": sum(
                1 for c in self.creatures if c.alive and c is not creature
            ),
            "total_allies": sum(
                1
                for c in self.creatures
                if c.alive and c is not creature and c.faction == creature.faction
            ),
            "total_enemies": sum(
                1
                for c in self.creatures
                if c.alive and c is not creature and c.faction != creature.faction
            ),
            # 'random' no se congela: se muestrea en cada lectura (perception())
            # cerca (radio de visión)
            "allies_near": len(allies),
            "enemies_near": len(enemies),
            "objects_near": len(rocks),
            "enemy_dist": enemy_dist,
            "enemy_dx": enemy_dx,
            "enemy_dy": enemy_dy,
            "ally_dist": ally_dist,
            "ally_dx": ally_dx,
            "ally_dy": ally_dy,
            "object_dist": object_dist,
            "object_dx": object_dx,
            "object_dy": object_dy,
            "roars_near": len(heard),
            "last_roar": str(heard[-1][3]) if heard else "",
        }

    def perception(self, creature, name):
        """Valor del snapshot del turno; 'random' se sortea en cada lectura."""
        if name == "random":
            return self.random.randint(0, 99)
        if name not in creature.perceptions:
            raise RuntimeFault(
                f"percepción desconocida o no inicializada '{name}'",
                filename=getattr(creature.species_def, "filename", None),
                code="E_RUN_007",
            )
        return creature.perceptions[name]

    # ------------------------------------------------------------------
    # Funciones reservadas: coordenadas ABSOLUTAS
    # ------------------------------------------------------------------

    def see(self, creature, x, y):
        """NONE si no se ve, si no, ALLY/ENEMY > OBJECT > GROUND.
        La propia casilla devuelve ALLY.
        Fuera del mapa pero dentro del radio devuelve OBJECT (muro)."""
        if not self.terrain.in_bounds(x, y):
            if self._distance_to(creature, x, y) <= creature.vision:
                return CONSTANTS["OBJECT"]
            return CONSTANTS["NONE"]
        if self._distance_to(creature, x, y) > creature.vision:
            return CONSTANTS["NONE"]
        other = self.creature_at(x, y)
        if other is not None:
            if other is creature:
                return CONSTANTS["ALLY"]
            return (
                CONSTANTS["ALLY"]
                if other.faction == creature.faction
                else CONSTANTS["ENEMY"]
            )
        if self.terrain.object_at(x, y) is not None:
            return CONSTANTS["OBJECT"]
        return CONSTANTS["GROUND"]

    def name_at(self, creature, x, y):
        """Nombre de lo que hay en (x, y), '' si no se ve o no hay nada.
        La propia casilla devuelve la especie de la criatura."""
        if self._distance_to(creature, x, y) > creature.vision:
            return ""
        other = self.creature_at(x, y)
        if other is not None:
            if other is creature:
                return creature.species  # propia casilla
            return other.species
        obj_name = self.terrain.object_name_at(x, y)
        if obj_name is not None:
            return obj_name
        return self.terrain.terrain_name_at(x, y)

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def move(self, creature, dx, dy, speed):
        """Avanza hasta `speed` casillas; se para ante roca, borde o bicho."""
        if (dx == 0 and dy == 0) or speed <= 0:
            return
        for _ in range(speed):
            nx, ny = creature.x + dx, creature.y + dy
            if not self.terrain.is_walkable(nx, ny):
                break
            if self.creature_at(nx, ny) is not None:
                break
            creature.x, creature.y = nx, ny

    def _hurt(self, creature, dx, dy, damage, kind):
        """Daña a quien haya en la casilla relativa; (0,0) es el terreno bajo
        la propia criatura, no la criatura misma. Daño <= 0 no hace nada."""
        if damage <= 0:
            return
        tx = creature.x + dx
        ty = creature.y + dy
        # Con (0,0) el objetivo es el terreno bajo la propia criatura.
        if dx == 0 and dy == 0:
            self._damage_terrain(creature, tx, ty, damage)
            return
        target = self.creature_at(tx, ty)
        if target is not None:
            target.health = target.health - damage
            if target.health <= 0:
                target.health = 0
                self.kill(target, f"{kind} de {creature.species}")
        else:
            self._damage_terrain(creature, tx, ty, damage)

    def _damage_terrain(self, creature, x, y, damage):
        """Reduce la reserva del objeto si hay uno; si no, la del terreno."""
        if not self.terrain.in_bounds(x, y):
            return
        self.terrain.damage_at(x, y, damage)

    def attack(self, creature, dx, dy, damage):
        self._hurt(creature, dx, dy, damage, "ataque")

    def consume(self, creature, dx, dy, damage, heal):
        """Consume attack y además el atacante gana "heal" de vida (si heal > 0)."""
        self._hurt(creature, dx, dy, damage, "consume")
        if not creature.alive:
            return
        if heal > 0:
            creature.health += heal  # sin tope máximo (spec 2.4)

    def reproduce(self, creature, dx, dy, health):
        """Nace en la casilla adyacente si está libre, la madre debe tener
        más de `health` puntos de vida y pierde esa cantidad. Si health <= 0,
        es un aborto natural (no se gana vida ni nacen crías inviables)."""
        if health <= 0:
            return
        nx, ny = creature.x + dx, creature.y + dy
        if not self.terrain.is_walkable(nx, ny):
            return
        if self.creature_at(nx, ny) is not None:
            return
        if creature.health <= health:
            return  # aborto natural: la madre no tiene suficiente vida
        creature.health = creature.health - health
        child = self.add_creature(creature.species_def, nx, ny)
        child.health = health
        child.born_tick = self.tick
        self._append_log(("nacimiento", self.tick, child.species, (nx, ny)))

    def roar(self, creature, value):
        """Registra el rugido: lo oyen quienes están en su radio de visión."""
        value = str(value)
        self.roars.append((self.tick, creature.x, creature.y, value))
        self._append_log(("rugido", self.tick, creature.species, value))

    def say(self, creature, value):
        """No toca el mundo: va al log (lo imprime la CLI)."""
        self._append_log(("dice", self.tick, creature.species, value))
