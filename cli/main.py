"""CLI de Instinct: compila archivos .ins, simula el mundo y muestra el resultado.

    python main.py criatura1.ins criatura2.ins [--ticks 100] [--width 40]
                    [--height 20] [--seed 7]

Carga recursos opcionales desde directorios terrains/, objects/, maps/ y
creatures/ si existen. Un .ins por especie, nacida en una casilla libre
aleatoria. Imprime los eventos ronda a ronda y un resumen final.
Corta en --ticks o cuando no queda nadie viva.
"""

import argparse
import os
import sys

from lang.compiler import compile_species
from lang.errors import InstinctError
from loaders.map_loader import MapLoader
from loaders.object_loader import ObjectLoader
from loaders.terrain_loader import TerrainLoader
from world.world import World

EVENT_WORDS = {
    "dice": lambda name, value: f"{name} dice: {value}",
    "rugido": lambda name, value: f"{name} ruge: {value}",
    "muerte": lambda name, value: f"{name} muere ({value})",
    "nacimiento": lambda name, value: f"{name} nace en {value}",
}


def load_species(path):
    """Lee y compila un .ins; devuelve el SpeciesDef o aborta con error."""
    species, error = try_load_species(path)
    if error is not None:
        print(error, file=sys.stderr)
        raise SystemExit(1)
    return species


def try_load_species(path):
    """Intenta cargar un .ins; devuelve (SpeciesDef, None) o (None, mensaje)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return compile_species(fh.read(), path), None
    except OSError as error:
        return None, f"error: no se pudo leer {path}: {error}"
    except InstinctError as error:
        return None, f"error: {error}"
    except Exception as error:  # 4.3: Red de seguridad para bugs internos
        return None, f"error interno en {path}: {error}"


def load_resources(terrains_dir, objects_dir, maps_dir):
    """Carga terrenos, objetos y mapas desde directorios.

    Devuelve (terrain_defs, object_defs, map_defs, errores).
    Los errores se reportan pero no detienen la carga de otros recursos.
    """
    terrain_defs = {}
    object_defs = {}
    map_defs = {}
    errors = []

    tloader = TerrainLoader(terrains_dir)
    tloader.load_all()
    terrain_defs = tloader.terrains
    errors.extend(tloader.errors)

    oloader = ObjectLoader(objects_dir, terrain_chars=terrain_defs)
    oloader.load_all()
    object_defs = oloader.objects
    errors.extend(oloader.errors)

    mloader = MapLoader(maps_dir, terrain_chars=terrain_defs, object_chars=object_defs)
    mloader.load_all()
    map_defs = mloader.maps
    errors.extend(mloader.errors)

    return terrain_defs, object_defs, map_defs, errors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Simulador de especies Instinct (.ins)"
    )
    parser.add_argument(
        "files",
        nargs="+",
        metavar="archivo.ins",
        help="especies que participan en la simulación",
    )
    parser.add_argument(
        "--ticks", type=int, default=100, help="máximo de rondas a simular (100)"
    )
    parser.add_argument("--width", type=int, default=40, help="ancho del mapa")
    parser.add_argument("--height", type=int, default=20, help="alto del mapa")
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="semilla del RNG para reproducción exacta",
    )
    parser.add_argument(
        "--terrains",
        default="terrains",
        help="directorio de terrenos .te (default: terrains)",
    )
    parser.add_argument(
        "--objects",
        default="objects",
        help="directorio de objetos .ob (default: objects)",
    )
    parser.add_argument(
        "--maps", default="maps", help="directorio de mapas .map (default: maps)"
    )
    parser.add_argument(
        "--map", default=None, help="nombre del mapa a usar (requiere --maps)"
    )
    args = parser.parse_args(argv)

    # 4.2: Validar argumentos CLI - deben ser >= 1
    if args.ticks < 1:
        print(
            f"error: --ticks debe ser >= 1 (se recibió {args.ticks})", file=sys.stderr
        )
        raise SystemExit(1)
    if args.width < 1:
        print(
            f"error: --width debe ser >= 1 (se recibió {args.width})", file=sys.stderr
        )
        raise SystemExit(1)
    if args.height < 1:
        print(
            f"error: --height debe ser >= 1 (se recibió {args.height})", file=sys.stderr
        )
        raise SystemExit(1)

    # Cargar recursos del mundo (terrenos, objetos, mapas)
    terrain_defs, object_defs, map_defs, errors = load_resources(
        args.terrains, args.objects, args.maps
    )
    for e in errors:
        print(f"error de carga: {e}", file=sys.stderr)

    # Seleccionar mapa si se pidió uno
    map_def = None
    if args.map:
        if args.map in map_defs:
            map_def = map_defs[args.map]
        else:
            available = ", ".join(sorted(map_defs.keys())) or "(ninguno)"
            print(
                f"error: mapa '{args.map}' no encontrado. Disponibles: {available}",
                file=sys.stderr,
            )
            raise SystemExit(1)

    # Compila las especies válidas; las inválidas se reportan y se omiten
    species = []
    for path in args.files:
        sp, error = try_load_species(path)
        if error is not None:
            print(error, file=sys.stderr)
            continue
        species.append((path, sp))
    if not species:
        print("error: no hay especies .ins válidas para simular", file=sys.stderr)
        raise SystemExit(1)

    # Construir el mundo: desde mapa si se seleccionó, o vacío por defecto
    if map_def is not None:
        world = World.from_loaders(map_def, terrain_defs, object_defs, seed=args.seed)
        print(f"mapa '{args.map}': {world.width}x{world.height}")
    else:
        world = World(
            args.width,
            args.height,
            seed=args.seed,
            terrain_defs=terrain_defs,
            object_defs=object_defs,
        )

    # 4.4: celdas libres ordenadas con el RNG sembrado del mundo
    free_cells = world.free_cells()
    world.random.shuffle(free_cells)

    for path, sp in species:
        if not free_cells:
            print("error: no hay casillas libres para nacer", file=sys.stderr)
            raise SystemExit(1)
        x, y = free_cells.pop()
        world.add_creature(sp, x, y)
        print(f"{path}: {sp.name} ({sp.faction}) nace en ({x}, {y})")

    shown = 0
    internal_error = False
    while world.tick < args.ticks and any(c.alive for c in world.creatures):
        try:
            world.run_round()
        except Exception as error:
            print(
                f"error interno de simulación: {type(error).__name__}: {error}",
                file=sys.stderr,
            )
            internal_error = True
            break
        entries, shown = world.log_entries_since(shown)
        for kind, tick, name, value in entries:
            print(f"  [t{tick}] " + EVENT_WORDS[kind](name, value))

    living = [c for c in world.creatures if c.alive]
    print(f"\n=== fin en tick {world.tick}: {len(living)} vivas ===")
    for c in living:
        print(
            f"  {c.species} ({c.faction}) hp {c.health} "
            f"edad {c.age}/{c.lifespan} en ({c.x}, {c.y})"
        )
    for kind, _tick, name, reason in world.log:
        if kind == "muerte":
            print(f"  {name} murió: {reason}")
    raise SystemExit(1 if internal_error else 0)


if __name__ == "__main__":
    sys.exit(main())
