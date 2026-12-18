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
        obligatorios y unicidad de char, y acumula errores sin detenerse.
        """
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.readlines()
        except OSError as exc:
            self.errors.append(f"{path}: no se pudo leer el archivo: {exc}")
            return

        name = None
        char = None
        resource_max = None
        regen = None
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

            if key == "terrain":
                name = value
            elif key == "char":
                char = value
            elif key == "resource_max":
                try:
                    resource_max = int(value)
                except ValueError:
                    self.errors.append(
                        f"{path}:{lineno}: resource_max debe ser un entero: {value!r}"
                    )
            elif key == "regen":
                try:
                    regen = int(value)
                except ValueError:
                    self.errors.append(
                        f"{path}:{lineno}: regen debe ser un entero: {value!r}"
                    )
            else:
                self.errors.append(
                    f"{path}:{lineno}: clave de terreno desconocida: {key}"
                )

        # Validar campos obligatorios
        if name is None:
            self.errors.append(f"{path}: falta 'terrain <nombre>'")
        if char is None:
            self.errors.append(f"{path}: falta 'char <c>'")
        if resource_max is None:
            self.errors.append(f"{path}: falta 'resource_max <n>'")
        if regen is None:
            self.errors.append(f"{path}: falta 'regen <n>'")

        # Si todo está bien, registrar el terreno (si el char no está duplicado)
        if name and char and resource_max is not None and regen is not None:
            if char in self.terrains:
                prev = self.terrains[char]
                self.errors.append(
                    f"{path}: char duplicado '{char}' "
                    f"(ya declarado en terreno '{prev.name}')"
                )
            else:
                self.terrains[char] = TerrainDef(
                    name=name,
                    char=char,
                    resource_max=resource_max,
                    regen=regen,
                )
