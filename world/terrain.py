"""Terreno del mundo: rejilla de casillas con terrenos y objetos nombrados.

Cada casilla tiene siempre un terreno (transitable u obstáculo) y, opcionalmente,
un objeto sobre él (nunca los dos a la vez: una casilla con objeto no se puede pisar).
Cada terreno declara resource_max y regen; cada objeto declara solo resource_max.

Cada capa guarda su propia reserva: el terreno bajo un objeto conserva la suya y
el objeto tiene la suya. Al final del tick el terreno se regenera hasta su
resource_max y los objetos con reserva <= 0 desaparecen.

Los char de terreno y objeto deben ser distintos entre sí.

Mantiene retrocompatibilidad con la API previa (GROUND/ROCK como enteros,
add_rock, terrain_at devuelve código entero, etc.).
"""

from loaders.object_loader import ObjectDef
from loaders.terrain_loader import TerrainDef

GROUND = 0
ROCK = 1

# Base obligatoria (spec 3.2): Grass ('.', 100, 2) y Rock ('#', 100)
DEFAULT_GRASS = TerrainDef("Grass", ".", 100, 2)
DEFAULT_ROCK = ObjectDef("Rock", "#", 100)


class Terrain:
    """Rejilla width x height de casillas con terreno, objeto opcional y reserva."""

    def __init__(self, width, height, terrain_defs=None, object_defs=None):
        self.width = width
        self.height = height
        # char -> TerrainDef / ObjectDef; la base Grass/Rock siempre existe
        self.terrain_defs = dict(terrain_defs or {})
        self.object_defs = dict(object_defs or {})
        if "." not in self.terrain_defs:
            self.terrain_defs["."] = DEFAULT_GRASS
        if "#" not in self.object_defs and "#" not in self.terrain_defs:
            self.object_defs["#"] = DEFAULT_ROCK

        # Terreno por defecto: el primer terreno declarado (o '.' si no hay).
        # FORA do mapa se comporta como ROCK (obstáculo indestructible).
        self._default_terrain_char = next(iter(self.terrain_defs), ".")
        default_def = self.terrain_defs.get(self._default_terrain_char)
        default_max = default_def.resource_max if default_def else 0

        self._terrain_char = [
            [self._default_terrain_char] * width for _ in range(height)
        ]
        self._object_char = [[None] * width for _ in range(height)]
        # Reservas separadas: terreno y objeto
        self._terrain_reserve = [[default_max] * width for _ in range(height)]
        self._object_reserve = [[0] * width for _ in range(height)]

    # ------------------------------------------------------------------
    # Consultas de bajo nivel
    # ------------------------------------------------------------------

    def in_bounds(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def terrain_at(self, x, y):
        """Código entero del terreno: GROUND (0) si transitable, ROCK (1) si no.
        Fuera del mapa devuelve ROCK."""
        if not self.in_bounds(x, y):
            return ROCK
        ch = self._terrain_char[y][x]
        # Un char de objeto sobre el terreno también hace la casilla no transitable
        if self._object_char[y][x] is not None:
            return ROCK
        if ch == ".":
            return GROUND
        # Cualquier otro terreno sin definir se trata como obstáculo por defecto
        defn = self.terrain_defs.get(ch)
        if defn is None:
            return ROCK
        return GROUND  # terrenos definidos son transitables

    def terrain_name_at(self, x, y):
        """Nombre del terreno de la casilla (texto) o '' si no se conoce / fuera."""
        if not self.in_bounds(x, y):
            return ""
        ch = self._terrain_char[y][x]
        defn = self.terrain_defs.get(ch)
        return defn.name if defn else ch

    def object_at(self, x, y):
        """Char del objeto en la casilla, o None si no hay objeto."""
        if not self.in_bounds(x, y):
            return None
        return self._object_char[y][x]

    def object_name_at(self, x, y):
        """Nombre del objeto de la casilla, o None si no hay objeto."""
        ch = self.object_at(x, y)
        if ch is None:
            return None
        defn = self.object_defs.get(ch)
        return defn.name if defn else ch

    def terrain_reserve_at(self, x, y):
        """Reserva del terreno de la casilla (incluso debajo de un objeto)."""
        if not self.in_bounds(x, y):
            return 0
        return self._terrain_reserve[y][x]

    def object_reserve_at(self, x, y):
        """Reserva del objeto de la casilla, o 0 si no hay objeto."""
        if not self.in_bounds(x, y) or self._object_char[y][x] is None:
            return 0
        return self._object_reserve[y][x]

    def reserve_at(self, x, y):
        """Reserva de la capa activa: objeto si lo hay, si no el terreno."""
        if not self.in_bounds(x, y):
            return 0
        if self._object_char[y][x] is not None:
            return self._object_reserve[y][x]
        return self._terrain_reserve[y][x]

    def is_walkable(self, x, y):
        """Una casilla se puede pisar si está dentro del mapa, no tiene objeto
        y su terreno es transitable."""
        if not self.in_bounds(x, y):
            return False
        if self._object_char[y][x] is not None:
            return False
        return self.terrain_at(x, y) == GROUND

    # ------------------------------------------------------------------
    # Mutadores
    # ------------------------------------------------------------------

    def add_rock(self, x, y):
        """Coloca un objeto roca en la casilla (API retrocompatible)."""
        self.set_object(x, y, "#")

    def set_terrain(self, x, y, char):
        """Asigna el terreno de una casilla por su char (no toca el objeto)."""
        if self.in_bounds(x, y):
            self._terrain_char[y][x] = char
            defn = self.terrain_defs.get(char)
            self._terrain_reserve[y][x] = defn.resource_max if defn is not None else 0

    def set_object(self, x, y, char_or_none):
        """Asigna (o quita, si es None) el objeto de una casilla."""
        if self.in_bounds(x, y):
            self._object_char[y][x] = char_or_none
            if char_or_none is None:
                self._object_reserve[y][x] = 0
            else:
                defn = self.object_defs.get(char_or_none)
                self._object_reserve[y][x] = (
                    defn.resource_max if defn is not None else 0
                )

    def set_reserve(self, x, y, amount):
        """Cambia la reserva de la capa activa (objeto si lo hay, si no terreno)."""
        if self.in_bounds(x, y):
            if self._object_char[y][x] is not None:
                self._object_reserve[y][x] = amount
            else:
                self._terrain_reserve[y][x] = amount

    def damage_at(self, x, y, damage):
        """Quita `damage` de reserva al objeto si lo hay; si no, al terreno.
        Un daño no positivo no altera reservas (no cura ni aumenta)."""
        if not self.in_bounds(x, y) or damage <= 0:
            return
        if self._object_char[y][x] is not None:
            self._object_reserve[y][x] = max(0, self._object_reserve[y][x] - damage)
        else:
            self._terrain_reserve[y][x] = max(0, self._terrain_reserve[y][x] - damage)

    # ------------------------------------------------------------------
    # Cierre de tick (spec 3.4)
    # ------------------------------------------------------------------

    def regen_all(self):
        """Todo terreno recupera `regen` de reserva sin pasar de resource_max."""
        for y in range(self.height):
            for x in range(self.width):
                ch = self._terrain_char[y][x]
                defn = self.terrain_defs.get(ch)
                if defn is None:
                    continue
                current = self._terrain_reserve[y][x]
                self._terrain_reserve[y][x] = min(
                    defn.resource_max, current + defn.regen
                )

    def remove_destroyed_objects(self):
        """Elimina objetos con reserva <= 0; queda solo el terreno debajo."""
        removed = 0
        for y in range(self.height):
            for x in range(self.width):
                if (
                    self._object_char[y][x] is not None
                    and self._object_reserve[y][x] <= 0
                ):
                    self._object_char[y][x] = None
                    self._object_reserve[y][x] = 0
                    removed += 1
        return removed

    # ------------------------------------------------------------------
    # Construcción desde un MapDef
    # ------------------------------------------------------------------

    @classmethod
    def from_map_def(cls, map_def, terrain_defs=None, object_defs=None):
        """Crea una rejilla a partir de un MapDef y los diccionarios de
        definiciones de terreno y objeto.

        Cada carácter de cada fila se resuelve: si es char de terreno, se
        asigna ese terreno; si es char de objeto, se asigna el primer terreno
        declarado como suelo y el objeto sobre él. Acepta diccionarios None
        usando los fallbacks base Grass/Rock.
        """
        terrain = cls(
            map_def.width, map_def.height,
            terrain_defs or {}, object_defs or {},
        )
        default_char = terrain._default_terrain_char
        for y, row in enumerate(map_def.rows):
            for x, ch in enumerate(row):
                if ch in terrain.object_defs:
                    terrain.set_terrain(x, y, default_char)
                    terrain.set_object(x, y, ch)
                elif ch in terrain.terrain_defs:
                    terrain.set_terrain(x, y, ch)
                    terrain.set_object(x, y, None)
                else:
                    # No debería ocurrir si el mapa fue validado, pero por seguridad:
                    terrain.set_terrain(x, y, default_char)
                    terrain.set_object(x, y, None)
        return terrain
