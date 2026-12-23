"""Cargador de mapas desde archivos .map (spec 3.3).

Un mapa declara:
    <nombre del mapa>          <- primera línea
    <fila de casillas>         <- cada línea siguiente, todas del mismo largo

Cada carácter es el char de un terreno o de un objeto cargado. Si es el de un
objeto, la casilla lleva ese objeto sobre el terreno.

Si un mapa usa un char que ningún terreno ni objeto cargado declara, el mapa
se rechaza con un mensaje que dice cuál es el char y en qué línea aparece, y
se sigue cargando los demás mapas.

Los errores se acumulan y se reportan todos juntos.
"""

import os
from dataclasses import dataclass, field


@dataclass
class MapDef:
    """Definición de un mapa cargada de un archivo .map."""

    name: str  # primera línea del archivo
    width: int  # número de columnas (largo de cada fila)
    height: int  # número de filas
    rows: list[str] = field(default_factory=list)  # una cadena por fila


class MapLoader:
    """Carga mapas desde un directorio de archivos .map.

    Valida que cada carácter de cada fila sea un char de terreno u objeto
    ya cargado, y que todas las filas tengan el mismo largo.
    """

    def __init__(self, directory="maps", terrain_chars=None, object_chars=None):
        self.directory = directory
        self.maps = {}  # nombre -> MapDef
        self.errors = []  # lista de strings con mensaje, archivo y línea
        self.terrain_chars = terrain_chars or {}
        self.object_chars = object_chars or {}

    # ------------------------------------------------------------------
    # Carga de todo el directorio
    # ------------------------------------------------------------------

    def load_all(self):
        """Carga todos los archivos .map del directorio.

        Los errores se acumulan en self.errors; un mapa con errores no
        impide cargar los demás.
        """
        if not os.path.isdir(self.directory):
            self.errors.append(f"directorio de mapas no encontrado: {self.directory}")
            return

        for filename in sorted(os.listdir(self.directory)):
            if not filename.endswith(".map"):
                continue
            self.load_file(os.path.join(self.directory, filename))

    # ------------------------------------------------------------------
    # Carga de un solo archivo
    # ------------------------------------------------------------------

    def load_file(self, path):
        """Carga un único archivo .map.

        La primera línea es el nombre. Las siguientes son filas de casillas.
        Valida largo uniforme y que cada char sea conocido.
        """
        try:
            with open(path, encoding="utf-8-sig") as fh:
                lines = fh.readlines()
        except OSError as exc:
            self.errors.append(f"{path}: no se pudo leer el archivo: {exc}")
            return

        start_errors = len(self.errors)

        # Quitar saltos de línea pero conservar el contenido de cada fila
        raw_lines = [line.rstrip("\n").rstrip("\r") for line in lines]

        # Eliminar líneas vacías al final (comunes al editar archivos)
        while raw_lines and raw_lines[-1] == "":
            raw_lines.pop()

        if not raw_lines:
            self.errors.append(f"{path}: el archivo está vacío")
            return

        # Primera línea: nombre del mapa
        name = raw_lines[0]
        if not name.strip():
            self.errors.append(f"{path}:1: el nombre del mapa no puede estar vacío")
            return

        # Filas de casillas
        rows = raw_lines[1:]

        if not rows:
            self.errors.append(f"{path}: el mapa '{name}' no tiene filas de casillas")
            return

        # Validar que todas las filas tengan el mismo largo
        width = len(rows[0])
        if width == 0:
            self.errors.append(f"{path}:2: la primera fila del mapa está vacía")
            return
        rows_ok = True
        for i, row in enumerate(rows, start=2):  # línea 2 en adelante (1-indexed)
            if len(row) != width:
                self.errors.append(
                    f"{path}:{i}: fila con largo {len(row)}, se esperaba {width}"
                )
                rows_ok = False

        # Validar cada carácter
        for offset, row in enumerate(rows):
            lineno = 2 + offset
            for col, ch in enumerate(row, start=1):
                if (
                    ch not in self.terrain_chars
                    and ch not in self.object_chars
                    and ch not in {".", "#"}
                ):
                    self.errors.append(
                        f"{path}:{lineno}:{col}: char desconocido {ch!r} "
                        f"(no declarado en ningún terreno u objeto)"
                    )

        if len(self.errors) != start_errors or not rows_ok:
            return

        if name in self.maps:
            self.errors.append(
                f"{path}:1: nombre de mapa duplicado '{name}' "
                f"(ya declarado en otro archivo)"
            )
            return

        self.maps[name] = MapDef(
            name=name,
            width=width,
            height=len(rows),
            rows=rows,
        )
