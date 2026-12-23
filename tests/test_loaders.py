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


# --------------------------------------------------------------------------
# Validaciones adicionales y recursos base del repositorio
# --------------------------------------------------------------------------


def test_terrain_loader_rejects_bad_char_negative_and_duplicate_keys():
    """char multichar, negativos y claves duplicadas se reportan con línea."""
    with tempfile.TemporaryDirectory() as d:
        write_file(
            os.path.join(d, "bad.te"),
            "terrain Bad\n"
            "char ab\n"
            "resource_max -5\n"
            "regen 2\n"
            "regen 3\n",
        )
        loader = TerrainLoader(d)
        loader.load_all()
        assert loader.terrains == {}
        text = "\n".join(loader.errors)
        assert "único carácter" in text
        assert "negativo" in text
        assert "duplicada" in text
        assert all("bad.te:" in e for e in loader.errors)
        assert all(any(ch.isdigit() for ch in e.split("bad.te:", 1)[1][:3]) for e in loader.errors)


def test_terrain_loader_duplicate_name_rejected():
    """Dos terrenos con el mismo nombre pero distinto char -> error."""
    with tempfile.TemporaryDirectory() as d:
        write_file(os.path.join(d, "a.te"), "terrain Grass\nchar .\nresource_max 10\nregen 1\n")
        write_file(os.path.join(d, "b.te"), "terrain Grass\nchar g\nresource_max 10\nregen 1\n")
        loader = TerrainLoader(d)
        loader.load_all()
        assert len(loader.terrains) == 1
        assert any("nombre" in e and "duplicado" in e for e in loader.errors)


def test_object_loader_rejects_bad_char_and_negative():
    """Objeto con char multichar o resource_max negativo no se carga."""
    with tempfile.TemporaryDirectory() as d:
        write_file(os.path.join(d, "bad.ob"), "object Bad\nchar ##\nresource_max -1\n")
        loader = ObjectLoader(d)
        loader.load_all()
        assert loader.objects == {}
        text = "\n".join(loader.errors)
        assert "único carácter" in text and "negativo" in text


def test_map_loader_duplicate_name_and_multiple_errors():
    """Mapa con nombre duplicado no pisa al primero; se acumulan errores con línea."""
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as md:
        write_file(os.path.join(td, "grass.te"), "terrain Grass\nchar .\nresource_max 10\nregen 1\n")
        tloader = TerrainLoader(td)
        tloader.load_all()
        write_file(os.path.join(md, "a.map"), "Same\n..\n..\n")
        write_file(os.path.join(md, "b.map"), "Same\n.X\n..\n")
        mloader = MapLoader(md, terrain_chars=tloader.terrains)
        mloader.load_all()
        assert "Same" in mloader.maps
        assert len(mloader.maps) == 1
        assert any("char desconocido" in e and "X" in e for e in mloader.errors)
        assert any("b.map:2" in e for e in mloader.errors)


def test_map_loader_accumulates_uneven_row_and_char_errors():
    """No se corta en la primera fila mala: reporta chars desconocidos también."""
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as md:
        write_file(os.path.join(td, "grass.te"), "terrain Grass\nchar .\nresource_max 10\nregen 1\n")
        tloader = TerrainLoader(td)
        tloader.load_all()
        write_file(os.path.join(md, "bad.map"), "Bad\n...\n..X\n.")
        mloader = MapLoader(md, terrain_chars=tloader.terrains)
        mloader.load_all()
        assert "Bad" not in mloader.maps
        text = "\n".join(mloader.errors)
        assert "fila con largo" in text and "char desconocido" in text



def test_loaders_tolerate_utf8_bom():
    """Archivos .te/.ob/.map con BOM UTF-8 se cargan igual que sin BOM."""
    with tempfile.TemporaryDirectory() as d:
        write_file(
            os.path.join(d, "grass.te"),
            "\ufeffterrain Grass\nchar .\nresource_max 100\nregen 2\n",
        )
        write_file(
            os.path.join(d, "rock.ob"),
            "\ufeffobject Rock\nchar #\nresource_max 100\n",
        )
        write_file(
            os.path.join(d, "plain.map"),
            "\ufeffPlain\n.#\n..\n",
        )
        tloader = TerrainLoader(d)
        tloader.load_all()
        assert tloader.errors == [] and "." in tloader.terrains
        assert tloader.terrains["."].name == "Grass"
        oloader = ObjectLoader(d, terrain_chars=tloader.terrains)
        oloader.load_all()
        assert oloader.errors == [] and "#" in oloader.objects
        assert oloader.objects["#"].name == "Rock"
        mloader = MapLoader(d, terrain_chars=tloader.terrains, object_chars=oloader.objects)
        mloader.load_all()
        assert mloader.errors == [], mloader.errors
        assert "Plain" in mloader.maps
        assert mloader.maps["Plain"].rows == [".#", ".."]


def test_map_loader_accepts_base_fallback_chars_without_files():
    """Un mapa con solo '.', '#' carga aunque no haya definiciones cargadas."""
    with tempfile.TemporaryDirectory() as md:
        write_file(os.path.join(md, "base.map"), "Base\n.#\n..\n")
        mloader = MapLoader(md, terrain_chars={}, object_chars={})
        mloader.load_all()
        assert mloader.errors == [], mloader.errors
        assert "Base" in mloader.maps


def test_repository_base_resources_load():
    """Los recursos base del repo cargan y los ejemplos .ins compilan."""
    from lang.compiler import compile_species

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tloader = TerrainLoader(os.path.join(root, "terrains"))
    tloader.load_all()
    assert tloader.errors == [], tloader.errors
    assert "." in tloader.terrains and tloader.terrains["."].name == "Grass"
    assert tloader.terrains["."].resource_max == 100
    assert tloader.terrains["."].regen == 2

    oloader = ObjectLoader(os.path.join(root, "objects"), terrain_chars=tloader.terrains)
    oloader.load_all()
    assert oloader.errors == [], oloader.errors
    assert "#" in oloader.objects and oloader.objects["#"].name == "Rock"
    assert oloader.objects["#"].resource_max == 100

    mloader = MapLoader(
        os.path.join(root, "maps"),
        terrain_chars=tloader.terrains,
        object_chars=oloader.objects,
    )
    mloader.load_all()
    assert mloader.errors == [], mloader.errors
    assert "valle" in mloader.maps or len(mloader.maps) >= 1

    creatures_dir = os.path.join(root, "creatures")
    files = sorted(f for f in os.listdir(creatures_dir) if f.endswith(".ins"))
    assert files, "faltan criaturas de ejemplo"
    for filename in files:
        with open(os.path.join(creatures_dir, filename), encoding="utf-8") as fh:
            sp = compile_species(fh.read(), filename)
            assert sp.name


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
