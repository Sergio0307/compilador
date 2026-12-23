"""Cargador de terrenos desde archivos .te

Un terreno declara:
    terrain <nombre>
    char <c>
    resource_max <n>
    regen <n>

La diferencia entre un terreno y un objeto es que el terreno tiene `regen`
y el objeto no. Los char deben ser distintos para cada terreno y objeto
cargado.

Los errores se acumulan y se reportan todos juntos, un archivo con errores
no se carga pero los demás sí.
"""

import os
from dataclasses import dataclass


@dataclass
class TerrainDef:
    """Definición de un terreno cargada de un archivo .te"""

    name: str  # "Grass"
    char: str  # "."
    resource_max: int  # 100
    regen: int  # 2


class TerrainLoader:
    """Carga definiciones de terreno desde un directorio de archivos .te."""

    KNOWN_KEYS = ("terrain", "char", "resource_max", "regen")

    def __init__(self, directory="terrains"):
        self.directory = directory
        self.terrains = {}  # char -> TerrainDef
        self.errors = []  # lista de strings con mensaje, archivo y línea

    # ------------------------------------------------------------------
    # Carga de todo el directorio
    # ------------------------------------------------------------------

    def load_all(self):
        """Carga todos los archivos .te del directorio.

        Los errores se acumulan en self.errors; un archivo con errores no
        impide cargar los demás.
        """
        if not os.path.isdir(self.directory):
            self.errors.append(
                f"directorio de terrenos no encontrado: {self.directory}"
            )
            return

        for filename in sorted(os.listdir(self.directory)):
            if not filename.endswith(".te"):
                continue
            self.load_file(os.path.join(self.directory, filename))

    # ------------------------------------------------------------------
    # Carga de un solo archivo
    # ------------------------------------------------------------------

    def load_file(self, path):
        """Carga un único archivo .te.

        Parsea las claves terrain/char/resource_max/regen, valida campos
        obligatorios, unicidad de char/nombre y valores no negativos, y
        acumula errores sin detenerse.
        """
        try:
            with open(path, encoding="utf-8-sig") as fh:
                lines = fh.readlines()
        except OSError as exc:
            self.errors.append(f"{path}: no se pudo leer el archivo: {exc}")
            return

        start_errors = len(self.errors)
        name = None
        name_line = None
        char = None
        char_line = None
        resource_max = None
        regen = None
        seen_keys = {}

        lineno = 0
        for raw in lines:
            lineno += 1
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            parts = line.split(None, 1)
            if len(parts) != 2:
                self.errors.append(f"{path}:{lineno}: línea mal formada: {raw!r}")
                continue

            key, value = parts[0], parts[1].strip()
            if key in seen_keys:
                self.errors.append(
                    f"{path}:{lineno}: clave duplicada '{key}' "
                    f"(ya definida en línea {seen_keys[key]})"
                )
                continue
            seen_keys[key] = lineno

            if key == "terrain":
                name = value
                name_line = lineno
            elif key == "char":
                if len(value) != 1 or value.isspace():
                    self.errors.append(
                        f"{path}:{lineno}: char debe ser un único carácter "
                        f"no vacío: {value!r}"
                    )
                else:
                    char = value
                    char_line = lineno
            elif key == "resource_max":
                try:
                    parsed = int(value)
                except ValueError:
                    self.errors.append(
                        f"{path}:{lineno}: resource_max debe ser un entero: {value!r}"
                    )
                else:
                    if parsed < 0:
                        self.errors.append(
                            f"{path}:{lineno}: resource_max no puede ser negativo: {parsed}"
                        )
                    else:
                        resource_max = parsed
            elif key == "regen":
                try:
                    parsed = int(value)
                except ValueError:
                    self.errors.append(
                        f"{path}:{lineno}: regen debe ser un entero: {value!r}"
                    )
                else:
                    if parsed < 0:
                        self.errors.append(
                            f"{path}:{lineno}: regen no puede ser negativo: {parsed}"
                        )
                    else:
                        regen = parsed
            else:
                self.errors.append(
                    f"{path}:{lineno}: clave de terreno desconocida: {key}"
                )

        # Validar campos obligatorios (con línea de referencia)
        missing_line = lineno or 1
        if name is None:
            self.errors.append(f"{path}:{missing_line}: falta 'terrain <nombre>'")
        if char is None and "char" not in seen_keys:
            self.errors.append(f"{path}:{missing_line}: falta 'char <c>'")
        if resource_max is None and "resource_max" not in seen_keys:
            self.errors.append(f"{path}:{missing_line}: falta 'resource_max <n>'")
        if regen is None and "regen" not in seen_keys:
            self.errors.append(f"{path}:{missing_line}: falta 'regen <n>'")

        # Si todo está bien, registrar el terreno
        if len(self.errors) != start_errors:
            return
        if not name or not char or resource_max is None or regen is None:
            return

        if char in self.terrains:
            prev = self.terrains[char]
            self.errors.append(
                f"{path}:{char_line or missing_line}: char duplicado '{char}' "
                f"(ya declarado en terreno '{prev.name}')"
            )
            return
        for prev in self.terrains.values():
            if prev.name == name:
                self.errors.append(
                    f"{path}:{name_line or missing_line}: nombre de terreno "
                    f"duplicado '{name}'"
                )
                return

        self.terrains[char] = TerrainDef(
            name=name,
            char=char,
            resource_max=resource_max,
            regen=regen,
        )
