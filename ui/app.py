"""Aplicación visual Pygame de Instinct — cuaderno de campo interactivo."""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from lang.compiler import compile_species
from lang.errors import InstinctError
from loaders.map_loader import MapLoader
from loaders.object_loader import ObjectLoader
from loaders.terrain_loader import TerrainLoader
from ui.console import LogConsole
from ui.editor import Button, draw_button
from ui.inspector import draw_inspector
from ui.renderer import WorldRenderer, cell_at_pixel
from ui.theme import (
    AMBER, AMBER_DARK, AMBER_HI, BORDER, FontBook, INK, MOSS, MUTED, PANEL,
    PANEL_ALT, PANEL_HI, PARCHMENT, SAGE,
    compute_layout, draw_divider, draw_field, draw_panel, draw_pill,
    draw_text, draw_truncated,
)
from world.world import World


WINDOW_W = 1240
WINDOW_H = 820
SPEEDS = (2, 10, 30)
DEFAULT_SPEED = 10

DEFAULT_LAYOUT = compute_layout(WINDOW_W, WINDOW_H)
MAP_RECT = DEFAULT_LAYOUT.map_canvas
SIDEBAR_RECT = DEFAULT_LAYOUT.sidebar
CONTROLS_RECT = DEFAULT_LAYOUT.controls
CONSOLE_RECT = DEFAULT_LAYOUT.console
INSPECTOR_RECT = DEFAULT_LAYOUT.inspector


@dataclass
class ResourceBundle:
    terrain_defs: dict = field(default_factory=dict)
    object_defs: dict = field(default_factory=dict)
    map_defs: dict = field(default_factory=dict)
    species: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)


def load_resources(base_dir="."):
    """Carga recursos en orden: terrenos, objetos, mapas y criaturas (spec 4.1)."""
    base = Path(base_dir)
    bundle = ResourceBundle()

    tloader = TerrainLoader(str(base / "terrains"))
    tloader.load_all()
    bundle.terrain_defs = tloader.terrains
    bundle.errors.extend(tloader.errors)

    oloader = ObjectLoader(str(base / "objects"), terrain_chars=bundle.terrain_defs)
    oloader.load_all()
    bundle.object_defs = oloader.objects
    bundle.errors.extend(oloader.errors)

    mloader = MapLoader(
        str(base / "maps"),
        terrain_chars=bundle.terrain_defs,
        object_chars=bundle.object_defs,
    )
    mloader.load_all()
    bundle.map_defs = mloader.maps
    bundle.errors.extend(mloader.errors)

    creatures_dir = base / "creatures"
    if not creatures_dir.is_dir():
        bundle.errors.append(f"directorio de criaturas no encontrado: {creatures_dir}")
    else:
        for path in sorted(creatures_dir.iterdir()):
            if path.suffix != ".ins":
                continue
            try:
                source = path.read_text(encoding="utf-8")
                species = compile_species(source, str(path))
            except OSError as error:
                bundle.errors.append(f"{path}: no se pudo leer el archivo: {error}")
                continue
            except InstinctError as error:
                bundle.errors.append(str(error))
                continue
            except Exception as error:
                bundle.errors.append(f"error interno en {path}: {error}")
                continue
            if species.name in bundle.species:
                bundle.errors.append(
                    f"{path}:{species.line}: especie duplicada '{species.name}'"
                )
                continue
            bundle.species[species.name] = species
    return bundle


class GameController:
    """Lógica de preparación/simulación, independiente de Pygame y del display."""

    def __init__(self, bundle, seed=None):
        self.bundle = bundle
        self.seed = seed
        self.map_names = sorted(bundle.map_defs.keys())
        self.species_names = sorted(bundle.species.keys())
        self.selected_map_name = self.map_names[0] if self.map_names else None
        self.selected_species_name = self.species_names[0] if self.species_names else None

        self.console = LogConsole()
        for error in bundle.errors:
            self.console.add_error(error)

        self.phase = "prep"          # "prep" o "play"
        self.mode = "place"          # "place" o "remove"
        self.paused = True
        self.speed = DEFAULT_SPEED
        self._accumulator = 0.0
        self.selected_creature = None
        self.hover_cell = None
        self.world = None
        self._new_world()
        if self.world is None:
            self.console.add_info(
                "No hay mapas cargados; no se puede preparar la simulación"
            )

    # ------------------------------------------------------------------
    # Mundo y selección
    # ------------------------------------------------------------------

    def _new_world(self):
        if self.selected_map_name and self.selected_map_name in self.bundle.map_defs:
            map_def = self.bundle.map_defs[self.selected_map_name]
            self.world = World.from_loaders(
                map_def,
                self.bundle.terrain_defs,
                self.bundle.object_defs,
                seed=self.seed,
            )
        else:
            self.world = None
        self.selected_creature = None
        self.hover_cell = None
        self._accumulator = 0.0
        self.console.reset_world()

    def select_map(self, name):
        if self.phase != "prep" or name not in self.map_names:
            return False
        self.selected_map_name = name
        self._new_world()
        self.console.add_info(f"Mapa seleccionado: {name}")
        return True

    def cycle_map(self, delta):
        if self.phase != "prep" or not self.map_names:
            return False
        index = self.map_names.index(self.selected_map_name)
        name = self.map_names[(index + delta) % len(self.map_names)]
        return self.select_map(name)

    def select_species(self, name):
        if self.phase != "prep" or name not in self.species_names:
            return False
        self.selected_species_name = name
        return True

    def cycle_species(self, delta):
        if self.phase != "prep" or not self.species_names:
            return False
        index = self.species_names.index(self.selected_species_name)
        name = self.species_names[(index + delta) % len(self.species_names)]
        return self.select_species(name)

    def set_mode(self, mode):
        if self.phase != "prep" or mode not in ("place", "remove"):
            return False
        self.mode = mode
        return True

    def toggle_mode(self):
        return self.set_mode("remove" if self.mode == "place" else "place")

    # ------------------------------------------------------------------
    # Edición en preparación (spec 4.2)
    # ------------------------------------------------------------------

    def place_at(self, x, y):
        if self.phase != "prep":
            return False
        if self.world is None:
            self.console.add_info("No hay mapa cargado")
            return False
        if self.selected_species_name not in self.bundle.species:
            self.console.add_info("No hay especie seleccionada")
            return False
        if not self.world.can_place(x, y):
            self.console.add_info(f"No se puede colocar en ({x}, {y})")
            return False
        species = self.bundle.species[self.selected_species_name]
        creature = self.world.add_creature(species, x, y)
        self.console.add_info(
            f"{creature.species} ({creature.faction}) colocado en ({x}, {y})"
        )
        return True

    def remove_at(self, x, y):
        if self.phase != "prep":
            return False
        if self.world is None:
            self.console.add_info("No hay mapa cargado")
            return False
        creature = self.world.creature_at(x, y)
        if creature is None:
            self.console.add_info(f"No hay criatura en ({x}, {y})")
            return False
        self.world.remove_creature(creature)
        if self.selected_creature is creature:
            self.selected_creature = None
        self.console.add_info(f"{creature.species} retirado de ({x}, {y})")
        return True

    def click_cell(self, x, y, button=1):
        if self.phase == "prep":
            if button == 3 or self.mode == "remove":
                return self.remove_at(x, y)
            return self.place_at(x, y)
        # En juego solo se permite inspeccionar, nunca editar
        if self.world is not None:
            self.selected_creature = self.world.creature_at(x, y)
        return False

    # ------------------------------------------------------------------
    # Tiempo: play/pausa/paso/velocidades/reinicio (spec 4.3/4.4)
    # ------------------------------------------------------------------

    def play_pause(self):
        if self.phase == "prep":
            if self.world is None:
                self.console.add_info("No hay mapa cargado")
                return False
            self.phase = "play"
            self.paused = False
            self._accumulator = 0.0
            self.console.add_info("Simulación iniciada")
            return True
        self.paused = not self.paused
        return True

    def _advance_round(self):
        """Ejecuta una ronda aislándola de errores internos inesperados."""
        try:
            self.world.run_round()
            return True
        except Exception as error:
            self.console.add_info(
                f"Error interno de simulación: {type(error).__name__}: {error}"
            )
            self.paused = True
            return False

    def step(self):
        if self.world is None:
            self.console.add_info("No hay mapa cargado")
            return 0
        if self.phase == "prep":
            self.phase = "play"
        self.paused = True
        self._accumulator = 0.0
        if not self._advance_round():
            return 0
        self.console.sync_world(self.world)
        return 1

    def set_speed(self, ticks_per_second):
        if ticks_per_second not in SPEEDS:
            return False
        self.speed = ticks_per_second
        self._accumulator = 0.0
        return True

    def reset(self):
        self.phase = "prep"
        self.mode = "place"
        self.paused = True
        self._new_world()
        if self.world is None:
            self.console.add_info(
                "No hay mapas cargados; no se puede preparar la simulación"
            )
        else:
            self.console.add_info("Preparación reiniciada")
        return True

    def update(self, dt):
        if self.phase != "play" or self.paused or self.world is None:
            return 0
        if dt < 0:
            dt = 0.0
        self._accumulator += dt
        interval = 1.0 / self.speed
        steps = 0
        while self._accumulator >= interval and steps < 300:
            if not self._advance_round():
                break
            self._accumulator -= interval
            steps += 1
        if steps:
            self.console.sync_world(self.world)
        return steps


class GameApp:
    """Ventana Pygame: layout adaptable, controles claros, atajos y fullscreen."""

    def __init__(self, screen, controller):
        self.screen = screen
        self.controller = controller
        self.window_size = (WINDOW_W, WINDOW_H)
        self.fullscreen = bool(screen.get_flags() & pygame.FULLSCREEN)
        self.running = True
        self.hover_pos = None
        self.open_dropdown = None       # None | "map" | "species"
        self.dropdown_scroll = 0
        self.dropdown_highlight = 0
        self.layout = None
        self.fonts = None
        self.renderer = None
        self._refresh_layout()

    # ------------------------------------------------------------------
    # Ventana / fullscreen / layout
    # ------------------------------------------------------------------

    def _window_flags(self):
        # En Wayland SDL ignora tamaños al pedir RESIZABLE y no restaura bien
        # desde fullscreen; usamos ventana fija y el layout sigue adaptándose
        # a fullscreen. En X11/Windows permitimos redimensionar la ventana.
        try:
            driver = pygame.display.get_driver()
        except pygame.error:
            driver = ""
        return 0 if driver == "wayland" else pygame.RESIZABLE

    def _refresh_layout(self):
        w, h = self.screen.get_size()
        self.layout = compute_layout(w, h)
        self.fonts = FontBook(self.layout.scale)
        self.renderer = WorldRenderer(self.fonts)

    def toggle_fullscreen(self):
        """Alterna ventana ↔ pantalla completa y recalcula todo el layout."""
        try:
            if self.fullscreen:
                self.screen = pygame.display.set_mode(
                    self.window_size, self._window_flags()
                )
                self.fullscreen = False
            else:
                self.window_size = self.screen.get_size()
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                self.fullscreen = True
            self._refresh_layout()
            return True
        except pygame.error:
            self.fullscreen = bool(self.screen.get_flags() & pygame.FULLSCREEN)
            return False

    def _handle_resize(self, size):
        if self.fullscreen:
            return
        new_w = max(720, int(size[0]))
        new_h = max(520, int(size[1]))
        self.window_size = (new_w, new_h)
        try:
            self.screen = pygame.display.set_mode(self.window_size, self._window_flags())
        except pygame.error:
            return
        self._refresh_layout()

    # ------------------------------------------------------------------
    # Menús desplegables de mapa y especie
    # ------------------------------------------------------------------

    def _dropdown_items(self, kind):
        if kind == "map":
            return list(self.controller.map_names)
        if kind == "species":
            return list(self.controller.species_names)
        return []

    def _dropdown_field_rect(self, kind):
        geom = self._control_geometry()
        if kind == "map":
            return geom["map_row_field"]
        return geom["species_row_field"]

    def _dropdown_metrics(self):
        kind = self.open_dropdown
        if not kind:
            return None
        c = self.controller
        items = self._dropdown_items(kind)
        if not items:
            return None
        field = self._dropdown_field_rect(kind)
        scale = self.layout.scale
        row_h = max(24, int(round(32 * scale)))
        gap = max(4, int(round(6 * scale)))
        margin = self.layout.margin
        desired = min(len(items), 12)
        below_space = max(0, self.layout.height - margin - (field.bottom + gap))
        above_space = max(0, field.y - gap - margin)
        max_below = below_space // row_h
        max_above = above_space // row_h
        if max_below >= desired:
            visible = desired
            open_above = False
        elif max_above > max_below:
            visible = max(1, min(desired, max_above))
            open_above = True
        else:
            visible = max(1, min(desired, max_below or 1))
            open_above = False
        if open_above:
            list_y = field.y - gap - visible * row_h
        else:
            list_y = field.bottom + gap
        rect = pygame.Rect(field.x, list_y, field.w, visible * row_h)
        max_scroll = max(0, len(items) - visible)
        scroll = max(0, min(self.dropdown_scroll, max_scroll))
        self.dropdown_scroll = scroll
        selected = (
            c.selected_map_name if kind == "map" else c.selected_species_name
        )
        selected_index = items.index(selected) if selected in items else 0
        return {
            "kind": kind,
            "items": items,
            "field": field,
            "row_h": row_h,
            "visible": visible,
            "list_rect": rect,
            "scroll": scroll,
            "max_scroll": max_scroll,
            "selected_index": selected_index,
            "open_above": open_above,
        }

    def _open_dropdown(self, kind):
        c = self.controller
        if c.phase != "prep":
            return False
        items = self._dropdown_items(kind)
        if not items:
            return False
        if self.open_dropdown == kind:
            self._close_dropdown()
            return False
        self.open_dropdown = kind
        self.dropdown_scroll = 0
        selected = (
            c.selected_map_name if kind == "map" else c.selected_species_name
        )
        idx = items.index(selected) if selected in items else 0
        self.dropdown_highlight = idx
        metrics = self._dropdown_metrics()
        if metrics is not None:
            visible = metrics["visible"]
            max_scroll = max(0, len(items) - visible)
            scroll = idx - visible + 1 if idx >= visible else 0
            self.dropdown_scroll = max(0, min(scroll, max_scroll))
        return True

    def _close_dropdown(self):
        self.open_dropdown = None
        self.dropdown_scroll = 0
        self.dropdown_highlight = 0

    def _set_dropdown_highlight(self, index):
        metrics = self._dropdown_metrics()
        if metrics is None:
            return
        items = metrics["items"]
        if not items:
            return
        index %= len(items)
        self.dropdown_highlight = index
        visible = metrics["visible"]
        scroll = self.dropdown_scroll
        if index < scroll:
            scroll = index
        elif index >= scroll + visible:
            scroll = index - visible + 1
        max_scroll = max(0, len(items) - visible)
        self.dropdown_scroll = max(0, min(scroll, max_scroll))

    def _dropdown_row_at(self, pos):
        metrics = self._dropdown_metrics()
        if metrics is None or pos is None:
            return None
        rect = metrics["list_rect"]
        if not rect.collidepoint(pos):
            return None
        row = (pos[1] - rect.y) // metrics["row_h"]
        index = metrics["scroll"] + row
        if 0 <= row < metrics["visible"] and 0 <= index < len(metrics["items"]):
            return index
        return None

    def _select_dropdown_index(self, index):
        metrics = self._dropdown_metrics()
        if metrics is None:
            return False
        items = metrics["items"]
        if not (0 <= index < len(items)):
            return False
        kind = metrics["kind"]
        chosen = items[index]
        self._close_dropdown()
        if kind == "map":
            return self.controller.select_map(chosen)
        return self.controller.select_species(chosen)

    def _draw_dropdown(self, surface):
        c = self.controller
        if not self.open_dropdown:
            return
        if c.phase != "prep":
            self._close_dropdown()
            return
        metrics = self._dropdown_metrics()
        if metrics is None:
            self._close_dropdown()
            return

        rect = metrics["list_rect"]
        kind = metrics["kind"]
        items = metrics["items"]
        row_h = metrics["row_h"]
        visible = metrics["visible"]
        scroll = metrics["scroll"]
        fonts = self.fonts
        current = c.selected_map_name if kind == "map" else c.selected_species_name
        hover_index = self._dropdown_row_at(self.hover_pos)
        highlight = hover_index if hover_index is not None else self.dropdown_highlight

        shadow = rect.move(5, 6)
        draw_panel(surface, shadow, fill=(7, 12, 10), border=None, radius=8)
        draw_panel(surface, rect, fill=PANEL, border=AMBER_DARK, radius=8)

        previous_clip = surface.get_clip()
        surface.set_clip(rect.inflate(-2, -2))
        try:
            for row in range(visible):
                index = scroll + row
                if index >= len(items):
                    break
                item = items[index]
                row_rect = pygame.Rect(
                    rect.x + 2, rect.y + row * row_h, rect.w - 4, row_h
                )
                selected = item == current
                if index == highlight:
                    pygame.draw.rect(
                        surface, PANEL_HI, row_rect.inflate(-2, -2), border_radius=4
                    )
                if selected:
                    pygame.draw.rect(
                        surface, AMBER,
                        (row_rect.x + 4, row_rect.y + 5, 3, max(4, row_h - 10)),
                        border_radius=2,
                    )
                text_color = AMBER_HI if selected else (
                    PARCHMENT if index == highlight else SAGE
                )
                secondary = ""
                if kind == "species":
                    sp = c.bundle.species.get(item)
                    if sp is not None:
                        secondary = sp.faction
                elif kind == "map":
                    md = c.bundle.map_defs.get(item)
                    if md is not None:
                        secondary = f"{md.width}×{md.height}"
                sec_img = (
                    fonts.mono_small.render(secondary, True, MUTED)
                    if secondary else None
                )
                reserve = 0
                if sec_img is not None and sec_img.get_width() + 70 <= row_rect.w:
                    reserve = sec_img.get_width() + 12
                    surface.blit(
                        sec_img,
                        (
                            row_rect.right - 10 - sec_img.get_width(),
                            row_rect.y + (row_rect.h - sec_img.get_height()) // 2,
                        ),
                    )
                right_scroll = 12 if metrics["max_scroll"] > 0 else 0
                max_text_w = max(20, row_rect.w - 22 - reserve - right_scroll)
                draw_truncated(
                    surface, fonts.body, item, row_rect.x + 14, row_rect.centery,
                    max_text_w, text_color, anchor_y="center",
                )
        finally:
            surface.set_clip(previous_clip)

        if metrics["max_scroll"] > 0:
            track = pygame.Rect(rect.right - 6, rect.y + 5, 3, rect.h - 10)
            pygame.draw.rect(surface, BORDER, track, border_radius=2)
            thumb_h = max(16, int(track.h * visible / max(1, len(items))))
            thumb_y = track.y + int(
                (track.h - thumb_h) * scroll / max(1, metrics["max_scroll"])
            )
            thumb = pygame.Rect(track.x, thumb_y, 3, thumb_h)
            pygame.draw.rect(surface, SAGE, thumb, border_radius=2)
        pygame.draw.rect(surface, AMBER_DARK, rect, 1, border_radius=8)

    # ------------------------------------------------------------------
    # Geometría de controles
    # ------------------------------------------------------------------

    def _control_geometry(self):
        rect = self.layout.controls
        s = min(self.layout.scale, rect.h / 336.0)
        pad = max(8, int(round(14 * s)))
        x = rect.x + pad
        w = max(120, rect.w - pad * 2)
        y = rect.y + pad
        gap = max(5, int(round(8 * s)))
        row_h = max(24, int(round(40 * s)))
        small_h = max(22, int(round(34 * s)))
        title_h = int(round(22 * s))
        sub_h = int(round(16 * s))

        geom = {
            "title_pos": (x, y),
            "sub_pos": (x, y + title_h),
            "pad": pad,
            "gap": gap,
            "row_h": row_h,
            "small_h": small_h,
        }
        y += title_h + sub_h + gap
        geom["map_row"] = pygame.Rect(x, y, w, row_h)
        y += row_h + gap
        geom["species_row"] = pygame.Rect(x, y, w, row_h)
        y += row_h + gap
        geom["mode_row"] = pygame.Rect(x, y, w, small_h)
        y += small_h + gap
        geom["play_row"] = pygame.Rect(x, y, w, row_h)
        y += row_h + gap
        geom["speed_row"] = pygame.Rect(x, y, w, small_h)
        y += small_h + gap
        geom["reset_row"] = pygame.Rect(x, y, w, small_h)

        arrow_w = max(24, int(round(32 * s)))
        inner_gap = max(4, int(round(6 * s)))
        for key in ("map_row", "species_row"):
            row = geom[key]
            geom[key + "_prev"] = pygame.Rect(row.x, row.y, arrow_w, row.h)
            geom[key + "_next"] = pygame.Rect(row.right - arrow_w, row.y, arrow_w, row.h)
            geom[key + "_field"] = pygame.Rect(
                row.x + arrow_w + inner_gap,
                row.y,
                max(40, row.w - 2 * (arrow_w + inner_gap)),
                row.h,
            )

        mode_row = geom["mode_row"]
        half = (mode_row.w - inner_gap) // 2
        geom["mode_place"] = pygame.Rect(mode_row.x, mode_row.y, half, mode_row.h)
        geom["mode_remove"] = pygame.Rect(
            mode_row.x + half + inner_gap, mode_row.y,
            mode_row.w - half - inner_gap, mode_row.h,
        )

        play_row = geom["play_row"]
        play_w = int((play_row.w - inner_gap) * 0.58)
        geom["play"] = pygame.Rect(play_row.x, play_row.y, play_w, play_row.h)
        geom["step"] = pygame.Rect(
            play_row.x + play_w + inner_gap, play_row.y,
            play_row.w - play_w - inner_gap, play_row.h,
        )

        speed_row = geom["speed_row"]
        third = (speed_row.w - inner_gap * 2) // 3
        for i, tps in enumerate(SPEEDS):
            bw = third if i < 2 else speed_row.w - (third + inner_gap) * 2
            geom[f"speed_{tps}"] = pygame.Rect(
                speed_row.x + i * (third + inner_gap), speed_row.y, bw, speed_row.h
            )

        geom["reset"] = geom["reset_row"].copy()
        return geom

    def _fullscreen_button_rect(self):
        s = self.layout.scale
        w = max(150, int(round(196 * s)))
        h = max(28, int(round(36 * s)))
        return pygame.Rect(
            self.layout.width - self.layout.margin - w,
            self.layout.header.centery - h // 2,
            w,
            h,
        )

    def _buttons(self):
        c = self.controller
        geom = self._control_geometry()
        editing = c.phase == "prep"
        has_world = c.world is not None
        map_editable = editing and bool(c.map_names)
        species_editable = editing and bool(c.species_names)
        placement_editable = editing and has_world
        s = self.layout.scale

        buttons = [
            Button(
                self._fullscreen_button_rect(),
                "Salir a ventana" if self.fullscreen else "Pantalla completa",
                "fullscreen",
                icon="window" if self.fullscreen else "fullscreen",
                kind="secondary",
                active=self.fullscreen,
            ),
            Button(geom["map_row_prev"], "‹", "map_prev", disabled=not map_editable),
            Button(geom["map_row_field"], "", "open_map_menu", disabled=not map_editable),
            Button(geom["map_row_next"], "›", "map_next", disabled=not map_editable),
            Button(geom["species_row_prev"], "‹", "species_prev", disabled=not species_editable),
            Button(geom["species_row_field"], "", "open_species_menu", disabled=not species_editable),
            Button(geom["species_row_next"], "›", "species_next", disabled=not species_editable),
            Button(
                geom["mode_place"], "Colocar", "mode_place",
                active=(c.mode == "place"), disabled=not placement_editable,
                kind="secondary",
            ),
            Button(
                geom["mode_remove"], "Quitar", "mode_remove",
                active=(c.mode == "remove"), disabled=not placement_editable,
                kind="danger",
            ),
        ]

        play_label = "Play" if c.phase == "prep" else ("Reanudar" if c.paused else "Pausa")
        play_icon = "play" if c.phase == "prep" or c.paused else "pause"
        buttons.append(
            Button(
                geom["play"], play_label, "play_pause",
                icon=play_icon, kind="primary", disabled=not has_world,
            )
        )
        buttons.append(
            Button(
                geom["step"], "Paso", "step",
                icon="step", disabled=not has_world,
            )
        )
        for tps in SPEEDS:
            buttons.append(
                Button(
                    geom[f"speed_{tps}"], f"{tps} tps", f"speed_{tps}",
                    active=(c.speed == tps), disabled=not has_world,
                )
            )
        reset_label = "Limpiar preparación" if c.phase == "prep" else "Reiniciar"
        buttons.append(
            Button(
                geom["reset"], reset_label, "reset",
                disabled=not has_world,
            )
        )
        return buttons

    def _dispatch(self, action):
        c = self.controller
        if action == "open_map_menu":
            self._open_dropdown("map")
            return
        if action == "open_species_menu":
            self._open_dropdown("species")
            return
        self._close_dropdown()
        if action == "fullscreen":
            self.toggle_fullscreen()
        elif action == "map_prev":
            c.cycle_map(-1)
        elif action == "map_next":
            c.cycle_map(1)
        elif action == "species_prev":
            c.cycle_species(-1)
        elif action == "species_next":
            c.cycle_species(1)
        elif action == "mode_place":
            c.set_mode("place")
        elif action == "mode_remove":
            c.set_mode("remove")
        elif action == "toggle_mode":
            c.toggle_mode()
        elif action == "play_pause":
            c.play_pause()
        elif action == "step":
            c.step()
        elif action.startswith("speed_"):
            c.set_speed(int(action.split("_", 1)[1]))
        elif action == "reset":
            c.reset()

    # ------------------------------------------------------------------
    # Eventos
    # ------------------------------------------------------------------

    def handle_event(self, event):
        c = self.controller
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.VIDEORESIZE:
            self._close_dropdown()
            self._handle_resize((event.w, event.h))
            return
        if event.type == pygame.MOUSEWHEEL and self.open_dropdown:
            metrics = self._dropdown_metrics()
            if metrics is not None:
                max_scroll = metrics["max_scroll"]
                self.dropdown_scroll = max(
                    0, min(self.dropdown_scroll - event.y, max_scroll)
                )
            return
        if event.type == pygame.KEYDOWN:
            if self.open_dropdown:
                if event.key == pygame.K_ESCAPE:
                    self._close_dropdown()
                elif event.key == pygame.K_DOWN:
                    self._set_dropdown_highlight(self.dropdown_highlight + 1)
                elif event.key == pygame.K_UP:
                    self._set_dropdown_highlight(self.dropdown_highlight - 1)
                elif event.key in (
                    pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE
                ):
                    self._select_dropdown_index(self.dropdown_highlight)
                return
            if event.key == pygame.K_F11:
                self.toggle_fullscreen()
            elif event.key == pygame.K_ESCAPE:
                if self.fullscreen:
                    self.toggle_fullscreen()
                else:
                    self.running = False
            elif event.key == pygame.K_SPACE:
                c.play_pause()
            elif event.key == pygame.K_s:
                c.step()
            elif event.key == pygame.K_r:
                c.reset()
            elif event.key == pygame.K_m and c.phase == "prep":
                c.cycle_map(1)
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                if c.world is not None:
                    c.set_speed(SPEEDS[event.key - pygame.K_1])
            return
        if event.type == pygame.MOUSEMOTION:
            self.hover_pos = event.pos
            if self.open_dropdown:
                row_index = self._dropdown_row_at(event.pos)
                if row_index is not None:
                    self.dropdown_highlight = row_index
                c.hover_cell = None
                return
            c.hover_cell = cell_at_pixel(self.layout.map_canvas, c.world, event.pos)
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.hover_pos = event.pos
            if self.open_dropdown:
                if event.button == 1:
                    row_index = self._dropdown_row_at(event.pos)
                    if row_index is not None:
                        self._select_dropdown_index(row_index)
                        return
                    metrics = self._dropdown_metrics()
                    if metrics is not None:
                        kind = metrics["kind"]
                        other = "species" if kind == "map" else "map"
                        if (
                            self._dropdown_field_rect(other).collidepoint(event.pos)
                            and self._dropdown_items(other)
                        ):
                            self._close_dropdown()
                            self._open_dropdown(other)
                            return
                self._close_dropdown()
                return
            for button in self._buttons():
                if not button.disabled and button.contains(event.pos):
                    self._dispatch(button.action)
                    return
            if self.layout.map_canvas.collidepoint(event.pos):
                cell = cell_at_pixel(self.layout.map_canvas, c.world, event.pos)
                if cell is not None:
                    c.click_cell(cell[0], cell[1], button=event.button)

    # ------------------------------------------------------------------
    # Dibujo
    # ------------------------------------------------------------------

    def _draw_header(self, surface):
        c = self.controller
        layout = self.layout
        fonts = self.fonts
        header = layout.header
        pygame.draw.rect(surface, (18, 27, 23), header)
        pygame.draw.line(surface, BORDER, (0, header.bottom), (layout.width, header.bottom), 1)

        margin = layout.margin
        emblem = max(26, min(header.h - 16, int(round(38 * layout.scale))))
        emblem_rect = pygame.Rect(
            margin, header.centery - emblem // 2, emblem, emblem
        )
        pygame.draw.rect(surface, PANEL_ALT, emblem_rect, border_radius=emblem // 3)
        pygame.draw.rect(surface, AMBER, emblem_rect, 1, border_radius=emblem // 3)
        draw_text(
            surface, fonts.section, "I", emblem_rect.center, AMBER_HI, anchor="center"
        )

        title_x = emblem_rect.right + max(8, int(round(11 * layout.scale)))
        title_img = fonts.title.render("Instinct", True, PARCHMENT)
        sub_img = fonts.small.render("Cuaderno de campo", True, SAGE)
        block_h = title_img.get_height() + sub_img.get_height() - 2
        top = header.centery - block_h // 2
        surface.blit(title_img, (title_x, top))
        surface.blit(sub_img, (title_x, top + title_img.get_height() - 2))

        fs_rect = self._fullscreen_button_rect()
        draw_button(surface, fonts.button, self._buttons()[0], self.hover_pos)

        # Píldoras de estado
        if c.phase == "prep":
            state_text, dot = "Preparación", AMBER
        elif c.paused:
            state_text, dot = "En pausa", AMBER_HI
        else:
            state_text, dot = "En juego", MOSS

        world = c.world
        tick_value = world.tick if world is not None else 0
        living = (
            sum(1 for cr in world.creatures if cr.alive) if world is not None else 0
        )
        living_text = "1 viva" if living == 1 else f"{living} vivas"
        pills = [
            (state_text, fonts.small, dot),
            (f"Tick {tick_value:04d}", fonts.stat, None),
            (living_text, fonts.small, None),
        ]
        title_end = title_x + max(title_img.get_width(), sub_img.get_width())
        pill_x = title_end + max(18, int(round(26 * layout.scale)))
        max_pill_x = fs_rect.x - max(12, int(round(16 * layout.scale)))
        for text_value, font, dot_color in pills:
            width_est = font.size(text_value)[0] + 20 + (12 if dot_color else 0)
            if pill_x + width_est > max_pill_x:
                break
            rect = draw_pill(
                surface, font, text_value, (pill_x, header.centery),
                bg=PANEL_ALT, fg=PARCHMENT, border=BORDER, dot=dot_color,
            )
            pill_x = rect.right + max(6, int(round(8 * layout.scale)))

    def _draw_map_panel(self, surface):
        c = self.controller
        layout = self.layout
        fonts = self.fonts
        draw_panel(surface, layout.map_panel, fill=PANEL, border=BORDER, radius=10)

        # Cabecera del mapa: nombre + dimensiones + coordenada bajo cursor
        header = layout.map_header
        pad_in = max(8, int(round(12 * layout.scale)))
        hx = header.x + pad_in
        hy = header.centery
        map_name = c.selected_map_name or "Sin mapa"
        if c.world is not None:
            map_name = c.selected_map_name or f"Mapa {c.world.width}×{c.world.height}"
        draw_text(surface, fonts.tiny, "Mapa", (hx, hy), SAGE, anchor="midleft")
        label_x = hx + fonts.tiny.size("Mapa")[0] + 8
        draw_truncated(
            surface, fonts.map_title, map_name, label_x, hy,
            max(80, header.w - pad_in * 2 - 170),
            PARCHMENT, anchor_y="center",
        )
        right_text = ""
        if c.world is not None:
            dims = f"{c.world.width} × {c.world.height}"
            cell = c.hover_cell if c.hover_cell is not None else None
            if cell is not None:
                right_text = f"({cell[0]}, {cell[1]})  ·  {dims}"
            else:
                right_text = dims
        if right_text:
            draw_text(
                surface, fonts.mono_small, right_text,
                (header.right - pad_in, hy),
                MUTED, anchor="midright",
            )
        draw_divider(surface, header.x + pad_in, header.right - pad_in, header.bottom)

        # Mapa (canvas)
        self.renderer.draw_world(surface, layout.map_canvas, c.world, c)

        # Pie de pistas
        footer = layout.map_footer
        if c.phase == "prep":
            left_hint = (
                "Clic izquierdo: retirar criatura"
                if c.mode == "remove"
                else "Clic izquierdo: colocar criatura"
            )
            left_hint += "  ·  Clic derecho: retirar"
        else:
            left_hint = "Clic izquierdo: inspeccionar criatura"
        right_hint = "Espacio Play/Pausa · S Paso · R Reiniciar"
        avail_w = footer.w
        right_w = fonts.tiny.size(right_hint)[0]
        left_max = max(60, avail_w - right_w - 16)
        draw_truncated(
            surface, fonts.tiny, left_hint, footer.x, footer.centery,
            left_max, SAGE, anchor_y="center",
        )
        if right_w <= avail_w:
            draw_text(
                surface, fonts.tiny, right_hint,
                (footer.right, footer.centery), MUTED, anchor="midright",
            )

    def _draw_sidebar(self, surface):
        c = self.controller
        layout = self.layout
        fonts = self.fonts
        geom = self._control_geometry()
        controls = layout.controls
        draw_panel(surface, controls, fill=PANEL, border=BORDER, radius=10)

        if c.phase == "prep":
            heading = "Preparación"
            subtitle = "Elige mapa y especie, coloca criaturas y pulsa Play."
        elif c.paused:
            heading = "En pausa"
            subtitle = "Puedes reanudar, avanzar un tick o reiniciar."
        else:
            heading = "Observando"
            subtitle = "Solo controlas el tiempo de la simulación."
        draw_text(surface, fonts.section, heading, geom["title_pos"], PARCHMENT)
        sub_x, sub_y = geom["sub_pos"]
        draw_truncated(
            surface, fonts.small, subtitle, sub_x, sub_y,
            controls.w - geom["pad"] * 2, SAGE,
        )

        buttons = self._buttons()
        editing = c.phase == "prep"
        map_enabled = editing and bool(c.map_names)
        species_enabled = editing and bool(c.species_names)
        place_enabled = editing and c.world is not None

        map_hover = (
            self.hover_pos is not None
            and geom["map_row_field"].collidepoint(self.hover_pos)
        )
        species_hover = (
            self.hover_pos is not None
            and geom["species_row_field"].collidepoint(self.hover_pos)
        )
        draw_field(
            surface, geom["map_row_field"], "Mapa",
            c.selected_map_name or "(sin mapas)",
            fonts, disabled=not map_enabled,
            dropdown=True,
            open=(self.open_dropdown == "map" and map_enabled),
            hovered=map_hover and map_enabled,
        )
        draw_field(
            surface, geom["species_row_field"], "Especie",
            c.selected_species_name or "(sin especies)",
            fonts, disabled=not species_enabled,
            dropdown=True,
            open=(self.open_dropdown == "species" and species_enabled),
            hovered=species_hover and species_enabled,
        )

        mouse = self.hover_pos
        for button in buttons:
            if button.action in (
                "map_prev", "map_next", "species_prev", "species_next",
                "mode_place", "mode_remove", "play_pause", "step",
                "speed_2", "speed_10", "speed_30", "reset",
            ):
                draw_button(surface, fonts.button, button, mouse)

        c.console.render(
            surface, layout.console, fonts.mono_small,
            title_font=fonts.section, mono_font=fonts.mono_small,
        )
        draw_inspector(
            surface, layout.inspector, c.selected_creature,
            fonts.small, fonts.section, fonts.mono_small,
        )

    def draw(self):
        surface = self.screen
        surface.fill(INK)
        self._draw_header(surface)
        self._draw_map_panel(surface)
        self._draw_sidebar(surface)
        self._draw_dropdown(surface)
        pygame.display.flip()

    def loop(self, clock):
        while self.running:
            dt = clock.tick(60) / 1000.0
            for event in pygame.event.get():
                self.handle_event(event)
            self.controller.update(dt)
            self.draw()


def run(argv=None):
    """Inicia la aplicación gráfica Pygame (ventana redimensionable/fullscreen)."""
    args = list(argv or [])
    base_dir = "."
    seed = None
    start_fullscreen = "--fullscreen" in args
    if "--dir" in args:
        idx = args.index("--dir")
        if idx + 1 < len(args):
            base_dir = args[idx + 1]
    if "--seed" in args:
        idx = args.index("--seed")
        if idx + 1 < len(args):
            try:
                seed = int(args[idx + 1])
            except ValueError:
                seed = None

    pygame.init()
    pygame.display.set_caption("Instinct — Cuaderno de campo")
    driver = ""
    try:
        driver = pygame.display.get_driver()
    except pygame.error:
        pass
    window_flags = 0 if driver == "wayland" else pygame.RESIZABLE
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H), window_flags)
    clock = pygame.time.Clock()
    bundle = load_resources(base_dir)
    controller = GameController(bundle, seed=seed)
    app = GameApp(screen, controller)
    if start_fullscreen:
        app.toggle_fullscreen()
    try:
        app.loop(clock)
    finally:
        pygame.quit()
    return 0
