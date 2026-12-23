"""Tests de la UI Pygame: lógica de controlador y render headless."""

import os
from pathlib import Path

# Drivers dummy para poder inicializar pygame sin monitor en tests.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from ui.app import (
    GameApp,
    GameController,
    MAP_RECT,
    ResourceBundle,
    WINDOW_H,
    WINDOW_W,
    load_resources,
)
from ui.renderer import WorldRenderer, cell_at_pixel, map_metrics
from ui.theme import compute_layout
from world.world import World

ROOT = Path(__file__).resolve().parent.parent


def make_bundle():
    return load_resources(str(ROOT))


def test_load_resources_from_repo():
    bundle = make_bundle()
    assert bundle.errors == [], bundle.errors
    assert "." in bundle.terrain_defs
    assert bundle.terrain_defs["."].name == "Grass"
    assert "#" in bundle.object_defs
    assert bundle.object_defs["#"].name == "Rock"
    assert bundle.map_defs
    assert {"Hobbit", "Ent", "Dwarf", "Uruk"} <= set(bundle.species)


def test_load_resources_accumulates_errors_without_crashing(tmp_path):
    (tmp_path / "terrains").mkdir()
    (tmp_path / "terrains" / "bad.te").write_text(
        "terrain Bad\nchar ab\nresource_max -1\nregen 1\n", encoding="utf-8"
    )
    (tmp_path / "terrains" / "grass.te").write_text(
        "terrain Grass\nchar .\nresource_max 100\nregen 2\n", encoding="utf-8"
    )
    (tmp_path / "objects").mkdir()
    (tmp_path / "objects" / "rock.ob").write_text(
        "object Rock\nchar #\nresource_max 100\n", encoding="utf-8"
    )
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps" / "ok.map").write_text("Ok\n.#\n", encoding="utf-8")
    (tmp_path / "creatures").mkdir()
    (tmp_path / "creatures" / "bad.ins").write_text(
        "creature Bad\nstart:\nwait(1)\n", encoding="utf-8"
    )
    bundle = load_resources(str(tmp_path))
    # El terreno malo no se cargó, pero el mapa y el objeto sí, y hubo errores
    assert bundle.errors
    assert "Bad" not in {t.name for t in bundle.terrain_defs.values()}
    assert "Ok" in bundle.map_defs
    assert bundle.species == {}


def test_controller_placement_validation_and_removal():
    c = GameController(make_bundle(), seed=1)
    assert c.phase == "prep"
    c.select_species("Hobbit")
    # El mapa valle.map tiene rocas en (3, 1)
    assert not c.place_at(3, 1)
    assert not c.place_at(-1, 0)
    free = c.world.free_cells()
    x, y = free[0]
    assert c.place_at(x, y)
    assert c.world.creature_at(x, y) is not None
    assert not c.place_at(x, y)  # ocupada
    assert len(c.world.creatures) == 1
    # Quitar con click derecho o modo remove
    assert c.click_cell(x, y, button=3)
    assert c.world.creature_at(x, y) is None
    assert c.place_at(x, y)
    assert c.toggle_mode() and c.mode == "remove"
    assert c.click_cell(x, y, button=1)
    assert c.world.creature_at(x, y) is None
    assert not c.remove_at(x, y)


def test_controller_play_pause_step_speeds_and_lock():
    c = GameController(make_bundle(), seed=7)
    c.select_species("Uruk")
    free = c.world.free_cells()
    x, y = free[0]
    assert c.place_at(x, y)
    assert c.world.tick == 0

    # Play bloquea edición
    c.play_pause()
    assert c.phase == "play" and not c.paused
    free2 = c.world.free_cells()
    if free2:
        assert not c.place_at(*free2[0])
    assert not c.remove_at(x, y)
    assert len(c.world.creatures) == 1

    # Velocidades: 10 tps -> 0.5 s = 5 ticks; 30 tps -> 1/30 s = 1 tick
    c.set_speed(10)
    assert c.update(0.5) == 5
    assert c.world.tick == 5
    c.set_speed(30)
    assert c.update(1.0 / 30) == 1
    assert c.world.tick == 6
    assert c.set_speed(2)
    assert c.update(0.5) == 1

    # Pausa y paso
    c.play_pause()
    assert c.paused
    assert c.update(10.0) == 0
    assert c.step() == 1
    assert c.world.tick == 8  # step pausa y avanza 1

    # Reset vuelve a preparación limpia
    assert c.reset()
    assert c.phase == "prep"
    assert c.world.tick == 0
    assert c.world.creatures == []
    # Las líneas de carga se conservan; las de mundo se limpian
    assert isinstance(c.console.all_lines, list)


def test_controller_map_switch_and_inspector():
    c = GameController(make_bundle(), seed=3)
    c.select_species("Ent")
    free = c.world.free_cells()
    x, y = free[0]
    c.place_at(x, y)
    c.play_pause()
    c.click_cell(x, y, button=1)
    assert c.selected_creature is not None
    assert c.selected_creature.species == "Ent"
    c.play_pause()
    c.reset()
    # En preparación se puede cambiar mapa y recrea mundo
    names = c.map_names
    if len(names) > 1:
        first = c.selected_map_name
        c.cycle_map(1)
        assert c.selected_map_name != first
        c.cycle_map(-1)
        assert c.selected_map_name == first




def test_controller_without_maps_blocks_simulation():
    """Sin mapas cargados no se coloca ni se juega sobre un mundo sintético."""
    c = GameController(ResourceBundle())
    assert c.world is None
    assert not c.place_at(0, 0)
    assert not c.play_pause()
    assert c.step() == 0
    assert c.update(1.0) == 0
    lines = "\n".join(c.console.all_lines)
    assert "No hay mapa" in lines


def test_controller_isolates_internal_simulation_errors():
    """Un error interno durante run_round se registra y no tumba la UI."""
    c = GameController(make_bundle(), seed=1)
    c.play_pause()

    def boom():
        raise RuntimeError("fallo interno")

    c.world.run_round = boom
    assert c.step() == 0
    assert c.paused
    assert any("Error interno" in line for line in c.console.all_lines)


def test_ui_renderer_large_map_is_safe():
    """Mapas más grandes que el canvas no generan rects inválidos ni rompen el render."""
    w = World(1000, 900)
    w.terrain.add_rock(1, 1)
    surface = pygame.Surface((WINDOW_W, WINDOW_H))
    renderer = WorldRenderer()
    renderer.draw_world(surface, MAP_RECT, w)
    cell, ox, oy = map_metrics(MAP_RECT, w)
    assert cell == 1
    assert ox == MAP_RECT.x and oy == MAP_RECT.y
    assert cell_at_pixel(MAP_RECT, w, (MAP_RECT.x, MAP_RECT.y)) == (0, 0)



def test_layout_is_responsive_window_resize_and_fullscreen():
    """El layout cabe en ventana normal, redimensionada y pantalla completa."""
    for width, height in ((1240, 820), (1920, 1080), (900, 600), (1024, 768)):
        layout = compute_layout(width, height)
        assert layout.header.width == width
        assert layout.map_canvas.w > 0 and layout.map_canvas.h > 0
        assert layout.controls.bottom <= layout.console.top
        assert layout.console.bottom <= layout.inspector.top
        assert layout.inspector.bottom <= layout.sidebar.bottom
        assert layout.map_panel.right <= layout.sidebar.x
        assert layout.sidebar.right <= width
        assert layout.inspector.bottom <= height



def test_selector_dropdowns_mouse_keyboard_and_dismiss():
    """Los campos Mapa/Especie abren un menú desplegable con ratón y teclado."""
    bundle = make_bundle()
    c = GameController(bundle, seed=1)
    pygame.init()
    try:
        screen = pygame.display.set_mode((WINDOW_W, WINDOW_H), pygame.RESIZABLE)
        app = GameApp(screen, c)
        geom = app._control_geometry()

        # Abrir selección de mapa con clic en el campo central
        map_pos = geom["map_row_field"].center
        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"pos": map_pos, "button": 1}
        ))
        assert app.open_dropdown == "map"
        app.draw()
        metrics = app._dropdown_metrics()
        target = metrics["items"].index("Radiant vs Dire")
        row_y = int(
            metrics["list_rect"].y
            + (target - metrics["scroll"] + 0.5) * metrics["row_h"]
        )
        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"pos": (metrics["list_rect"].centerx, row_y), "button": 1},
        ))
        assert c.selected_map_name == "Radiant vs Dire"
        assert app.open_dropdown is None

        # Abrir selector de especie y elegir con flechas + Enter
        species_pos = app._control_geometry()["species_row_field"].center
        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"pos": species_pos, "button": 1}
        ))
        assert app.open_dropdown == "species"
        app.draw()
        items = app._dropdown_items("species")
        old_name = c.selected_species_name
        old_index = items.index(old_name)
        app.handle_event(pygame.event.Event(
            pygame.KEYDOWN, {"key": pygame.K_DOWN}
        ))
        expected = items[(old_index + 1) % len(items)]
        app.handle_event(pygame.event.Event(
            pygame.KEYDOWN, {"key": pygame.K_RETURN}
        ))
        assert c.selected_species_name == expected
        assert app.open_dropdown is None

        # Escape cierra sin cambiar; clic fuera también cierra
        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"pos": species_pos, "button": 1}
        ))
        assert app.open_dropdown == "species"
        app.handle_event(pygame.event.Event(
            pygame.KEYDOWN, {"key": pygame.K_ESCAPE}
        ))
        assert app.open_dropdown is None

        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"pos": species_pos, "button": 1}
        ))
        assert app.open_dropdown == "species"
        app.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"pos": (5, 5), "button": 1}
        ))
        assert app.open_dropdown is None
    finally:
        pygame.quit()


def test_fullscreen_toggle_and_f11():
    """El botón/F11 alterna pantalla completa y recalcula el layout."""
    bundle = make_bundle()
    c = GameController(bundle, seed=1)
    pygame.init()
    try:
        screen = pygame.display.set_mode((WINDOW_W, WINDOW_H), pygame.RESIZABLE)
        app = GameApp(screen, c)
        assert app.fullscreen is False
        assert any(b.action == "fullscreen" for b in app._buttons())
        assert app.toggle_fullscreen() is True
        assert app.fullscreen is True
        assert (app.layout.width, app.layout.height) == app.screen.get_size()
        app.draw()
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
        assert app.fullscreen is False
        assert (app.layout.width, app.layout.height) == app.screen.get_size()
        app.draw()
    finally:
        pygame.quit()


def test_ui_render_smoke_headless():
    bundle = make_bundle()
    c = GameController(bundle, seed=2)
    c.select_species("Hobbit")
    free = c.world.free_cells()
    x, y = free[0]
    c.place_at(x, y)
    c.play_pause()
    c.update(0.2)
    c.play_pause()

    pygame.init()
    try:
        screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        app = GameApp(screen, c)
        app.draw()
    finally:
        pygame.quit()


def test_run_ui_entrypoint_exists_and_package_main_removed():
    """La UI se ejecuta con run_ui.py; no queda el entrypoint python -m ui."""
    assert (ROOT / "run_ui.py").is_file()
    assert not (ROOT / "ui" / "__main__.py").exists()
