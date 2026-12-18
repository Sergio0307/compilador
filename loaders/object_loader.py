"""Cargador de objetos desde archivos .ob

Un objeto declara:
    object <nombre>
    char <c>
    resource_max <n>

La diferencia con un terreno es que el objeto no tiene `regen`.
Los char deben ser distintos para cada terreno y objeto cargado.

Los errores se acumulan y se reportan todos juntos, un archivo con errores
no se carga pero los demás sí.
"""

import os
from dataclasses import dataclass


@dataclass
class ObjectDef:
    """Definición de un objeto cargada de un archivo .ob"""

    name: str  # "Rock"
    char: str  # "#"
    resource_max: int  # 100


class ObjectLoader:
    """Carga definiciones de objeto desde un directorio de archivos .ob.

    Valida que el char no colisione con char de terrenos ya cargados.
    """

    def __init__(self, directory="objects", terrain_chars=None):
        self.directory = directory
        self.objects = {}  # char -> ObjectDef
        self.errors = []  # lista de strings con mensaje, archivo y línea
        self.terrain_chars = terrain_chars or {}

    # ------------------------------------------------------------------
    # Carga de todo el directorio
    # ------------------------------------------------------------------

    def load_all(self):
        """Carga todos los archivos .ob del directorio.

        Los errores se acumulan en self.errors, un archivo con errores no
        impide cargar los demás.
        """
        if not os.path.isdir(self.directory):
            self.errors.append(f"directorio de objetos no encontrado: {self.directory}")
            return

        for filename in sorted(os.listdir(self.directory)):
            if not filename.endswith(".ob"):
                continue
            self.load_file(os.path.join(self.directory, filename))

    # ------------------------------------------------------------------
    # Carga de un solo archivo
    # ------------------------------------------------------------------

    def load_file(self, path):
        """Carga un único archivo .ob.

        Parsea las claves object/char/resource_max, valida campos
        obligatorios y unicidad de char (frente a terrenos y objetos),
        y acumula errores sin detenerse.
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

            if key == "object":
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
            else:
                self.errors.append(
                    f"{path}:{lineno}: clave de objeto desconocida: {key}"
                )

        # Validar campos obligatorios
        if name is None:
            self.errors.append(f"{path}: falta 'object <nombre>'")
        if char is None:
            self.errors.append(f"{path}: falta 'char <c>'")
        if resource_max is None:
            self.errors.append(f"{path}: falta 'resource_max <n>'")

        # Si todo está bien, registrar el objeto (si el char no está duplicado)
        if name and char and resource_max is not None:
            # Char usado por un terreno ya cargado
            if char in self.terrain_chars:
                prev = self.terrain_chars[char]
                self.errors.append(
                    f"{path}: char duplicado '{char}' "
                    f"(ya declarado en terreno '{prev.name}')"
                )
                return
            # Char usado por otro objeto ya cargado
            if char in self.objects:
                prev = self.objects[char]
                self.errors.append(
                    f"{path}: char duplicado '{char}' "
                    f"(ya declarado en objeto '{prev.name}')"
                )
                return
            self.objects[char] = ObjectDef(
                name=name,
                char=char,
                resource_max=resource_max,
            )
