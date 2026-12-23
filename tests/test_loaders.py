"""Tests de los loaders de recursos: terrenos (.te), objetos (.ob) y mapas (.map)."""

import os
import tempfile

from loaders.map_loader import MapDef, MapLoader
from loaders.object_loader import ObjectDef, ObjectLoader
from loaders.terrain_loader import TerrainDef, TerrainLoader


def write_file(path, content):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


# --------------------------------------------------------------------------
# TerrainLoader
# --------------------------------------------------------------------------


def test_terrain_loader_basic():
    """Carga un archivo .te válido."""
    with tempfile.TemporaryDirectory() as d:
        write_file(
            os.path.join(d, "grass.te"),
            "terrain Grass\nchar .\nresource_max 100\nregen 2\n",
        )
        loader = TerrainLoader(d)
        loader.load_all()
        assert len(loader.errors) == 0, loader.errors
        assert "." in loader.terrains
        t = loader.terrains["."]
        assert t.name == "Grass"
        assert t.char == "."
        assert t.resource_max == 100
        assert t.regen == 2


def test_terrain_loader_missing_fields():
    """Faltan campos obligatorios -> errores acumulados."""
    with tempfile.TemporaryDirectory() as d:
        write_file(
            os.path.join(d, "bad.te"), "terrain Grass\nchar .\n"
        )  # falta resource_max y regen
        loader = TerrainLoader(d)
        loader.load_all()
        assert len(loader.errors) >= 2, loader.errors
        assert "." not in loader.terrains  # no se registró


def test_terrain_loader_duplicate_char():
    """Dos terrenos con el mismo char -> error y solo se queda el primero."""
    with tempfile.TemporaryDirectory() as d:
        write_file(
            os.path.join(d, "a.te"), "terrain A\nchar .\nresource_max 10\nregen 1\n"
        )
        write_file(
            os.path.join(d, "b.te"), "terrain B\nchar .\nresource_max 20\nregen 2\n"
        )
        loader = TerrainLoader(d)
        loader.load_all()
        assert len(loader.errors) >= 1, loader.errors
        assert loader.terrains["."].name == "A"  # alfabético: a.te primero


def test_terrain_loader_nonexistent_directory():
    """Directorio que no existe -> error, no crashea."""
    loader = TerrainLoader("/no/existe/terrains")
    loader.load_all()
    assert len(loader.errors) == 1
    assert "no encontrado" in loader.errors[0]


# --------------------------------------------------------------------------
# ObjectLoader
# --------------------------------------------------------------------------


def test_object_loader_basic():
    """Carga un archivo .ob válido."""
    with tempfile.TemporaryDirectory() as d:
        write_file(os.path.join(d, "rock.ob"), "object Rock\nchar #\nresource_max 100\n")
        loader = ObjectLoader(d)
        loader.load_all()
        assert len(loader.errors) == 0, loader.errors
        assert "#" in loader.objects
        o = loader.objects["#"]
        assert o.name == "Rock"
        assert o.char == "#"
        assert o.resource_max == 100


def test_object_loader_collides_with_terrain():
    """Un objeto con char de terreno ya cargado -> error."""
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as od:
        write_file(
            os.path.join(td, "grass.te"),
            "terrain Grass\nchar .\nresource_max 10\nregen 1\n",
        )
        write_file(os.path.join(od, "bad.ob"), "object Bad\nchar .\nresource_max 50\n")

        tloader = TerrainLoader(td)
        tloader.load_all()
        oloader = ObjectLoader(od, terrain_chars=tloader.terrains)
        oloader.load_all()

        assert len(oloader.errors) >= 1, oloader.errors
        assert "." not in oloader.objects


def test_object_loader_duplicate_char():
    """Dos objetos con el mismo char -> error."""
    with tempfile.TemporaryDirectory() as d:
        write_file(os.path.join(d, "a.ob"), "object A\nchar #\nresource_max 10\n")
        write_file(os.path.join(d, "b.ob"), "object B\nchar #\nresource_max 20\n")
        loader = ObjectLoader(d)
        loader.load_all()
        assert len(loader.errors) >= 1, loader.errors


# --------------------------------------------------------------------------
# MapLoader
# --------------------------------------------------------------------------


def test_map_loader_basic():
    """Carga un mapa válido con chars de terreno y objeto conocidos."""
    with (
        tempfile.TemporaryDirectory() as td,
        tempfile.TemporaryDirectory() as od,
        tempfile.TemporaryDirectory() as md,
    ):
        write_file(
            os.path.join(td, "grass.te"),
            "terrain Grass\nchar .\nresource_max 10\nregen 1\n",
        )
        write_file(os.path.join(od, "rock.ob"), "object Rock\nchar #\nresource_max 50\n")
        write_file(
            os.path.join(md, "plain.map"), "Plain\n....#....\n...###...\n....#....\n"
        )

        tloader = TerrainLoader(td)
        tloader.load_all()
        oloader = ObjectLoader(od, terrain_chars=tloader.terrains)
        oloader.load_all()
        mloader = MapLoader(
            md, terrain_chars=tloader.terrains, object_chars=oloader.objects
        )
        mloader.load_all()

        assert len(mloader.errors) == 0, mloader.errors
        assert "Plain" in mloader.maps
        mdef = mloader.maps["Plain"]
        assert mdef.width == 9
        assert mdef.height == 3
        assert mdef.rows[0] == "....#...."


def test_map_loader_unknown_char():
    """Un char no declarado -> error con archivo, línea y columna."""
    with (
        tempfile.TemporaryDirectory() as td,
        tempfile.TemporaryDirectory() as od,
        tempfile.TemporaryDirectory() as md,
    ):
        write_file(
            os.path.join(td, "grass.te"),
            "terrain Grass\nchar .\nresource_max 10\nregen 1\n",
        )
        write_file(os.path.join(md, "bad.map"), "Bad\n....X....\n.........\n")

        tloader = TerrainLoader(td)
        tloader.load_all()
        oloader = ObjectLoader(od, terrain_chars=tloader.terrains)
        oloader.load_all()
        mloader = MapLoader(
            md, terrain_chars=tloader.terrains, object_chars=oloader.objects
        )
        mloader.load_all()

        assert len(mloader.errors) >= 1, mloader.errors
        assert "char desconocido" in mloader.errors[0]
        assert "X" in mloader.errors[0]


def test_map_loader_uneven_rows():
    """Filas de distinto largo -> error."""
    with (
        tempfile.TemporaryDirectory() as td,
        tempfile.TemporaryDirectory() as od,
        tempfile.TemporaryDirectory() as md,
    ):
        write_file(
            os.path.join(td, "grass.te"),
            "terrain Grass\nchar .\nresource_max 10\nregen 1\n",
        )
        write_file(os.path.join(md, "uneven.map"), "Uneven\n.....\n......\n.....\n")

        tloader = TerrainLoader(td)
        tloader.load_all()
        oloader = ObjectLoader(od, terrain_chars=tloader.terrains)
        oloader.load_all()
        mloader = MapLoader(
            md, terrain_chars=tloader.terrains, object_chars=oloader.objects
        )
        mloader.load_all()

        assert len(mloader.errors) >= 1, mloader.errors


def test_map_loader_empty_file():
    """Mapa vacío -> error."""
    with tempfile.TemporaryDirectory() as md:
        write_file(os.path.join(md, "empty.map"), "")
        mloader = MapLoader(md)
        mloader.load_all()
        assert len(mloader.errors) >= 1, mloader.errors


# --------------------------------------------------------------------------
# Integración: World.from_loaders
# --------------------------------------------------------------------------


def test_world_from_loaders_integration():
    """Construir un World a partir de los loaders."""
    from world.world import World

    with (
        tempfile.TemporaryDirectory() as td,
        tempfile.TemporaryDirectory() as od,
        tempfile.TemporaryDirectory() as md,
    ):
        write_file(
            os.path.join(td, "grass.te"),
            "terrain Grass\nchar .\nresource_max 100\nregen 2\n",
        )
        write_file(os.path.join(od, "rock.ob"), "object Rock\nchar #\nresource_max 100\n")
        write_file(os.path.join(md, "test.map"), "Test\n....#....\n....#....\n")

        tloader = TerrainLoader(td)
        tloader.load_all()
        oloader = ObjectLoader(od, terrain_chars=tloader.terrains)
        oloader.load_all()
        mloader = MapLoader(
            md, terrain_chars=tloader.terrains, object_chars=oloader.objects
        )
        mloader.load_all()

        w = World.from_loaders(
            mloader.maps["Test"], tloader.terrains, oloader.objects, seed=42
        )

        assert w.width == 9
        assert w.height == 2
        assert w.terrain.terrain_name_at(0, 0) == "Grass"
        assert w.terrain.object_name_at(4, 0) == "Rock"
        assert not w.terrain.is_walkable(4, 0)  # roca no se pisa
