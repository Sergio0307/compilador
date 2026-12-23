"""Aplicación visual Pygame de Instinct.

Estado/controlador separado del dibujado (`GameController`) para poder probar
la lógica de preparación, play/pausa/paso/velocidades y reinicio sin display.
"""

import os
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
from ui.editor import Button, draw_button, draw_label, draw_panel
from ui.inspector import draw_inspector
from ui.renderer import WorldRenderer, cell_at_pixel
from world.world import World


WINDOW_W = 1240
WINDOW_H = 820
MAP_RECT = pygame.Rect(20, 60, 780, 740)
SIDEBAR_RECT = pygame.Rect(820, 20, 400, 780)
CONTROLS_RECT = pygame.Rect(835, 70, 370, 240)
CONSOLE_RECT = pygame.Rect(820, 320, 400, 300)
INSPECTOR_RECT = pygame.Rect(820, 630, 400, 170)

SPEEDS = (2, 10, 30)
DEFAULT_SPEED = 10


@dataclass
class ResourceBundle:
    terrain_defs: dict = field(default_factory=dict)
    object_defs: dict = field(default_factory=dict)
    map_defs: dict = field(default_factory=dict)
    species: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)


def load_resources(base_dir="."):
    """Carga recursos en orden: terrenos, objetos, mapas y criaturas (spec 4.1).

    Los errores se acumulan y se registran; los archivos válidos siguen cargando.
    """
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
            except Exception as error:  # Red de seguridad para errores internos
                bundle.errors.append(f"error interno en {path}: {error}")
                continue
            if species.name in bundle.species:
                bundle.errors.append(f"{path}: especie duplicada '{species.name}'")
                continue
            bundle.species[species.name] = species

    return bundle


class GameController:
    """Lógica de la aplicación sin dependencias de ventana/Pygame."""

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
            self.world = World(
                20,
                10,
                seed=self.seed,
                terrain_defs=self.bundle.terrain_defs,
                object_defs=self.bundle.object_defs,
            )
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
        if self.phase != "prep" or self.world is None:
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
        if self.phase != "prep" or self.world is None:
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
            self.phase = "play"
            self.paused = False
            self._accumulator = 0.0
            self.console.add_info("Simulación iniciada")
            return True
        self.paused = not self.paused
        return True

    def step(self):
        if self.world is None:
            return 0
        if self.phase == "prep":
            self.phase = "play"
        self.paused = True
        self._accumulator = 0.0
        self.world.run_round()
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
        # Tope de seguridad para no congelar la UI si dt es enorme
        while self._accumulator >= interval and steps < 300:
            self.world.run_round()
            self._accumulator -= interval
            steps += 1
        if steps:
            self.console.sync_world(self.world)
        return steps


class GameApp:
    """Ventana Pygame: eventos, dibujado y loop principal."""

    def __init__(self, screen, controller):
        self.screen = screen
        self.controller = controller
        self.renderer = WorldRenderer()
        if not pygame.font.get_init():
            pygame.font.init()
        self.font = pygame.font.Font(None, 20)
        self.small_font = pygame.font.Font(None, 16)
        self.title_font = pygame.font.Font(None, 28)
        self.running = True

    def _buttons(self):
        c = self.controller
        editing = c.phase == "prep"
        x0, y = 840, 80
        w_small, h = 58, 30
        buttons = [
            Button(pygame.Rect(x0, y, w_small, h), "<", "map_prev", disabled=not editing),
            Button(pygame.Rect(x0 + 66, y, 238, h),
                   f"Mapa: {c.selected_map_name or '(ninguno)'}", "noop", disabled=True),
            Button(pygame.Rect(x0 + 312, y, w_small, h), ">", "map_next", disabled=not editing),
        ]
        y += 38
        buttons += [
            Button(pygame.Rect(x0, y, w_small, h), "<", "species_prev", disabled=not editing),
            Button(pygame.Rect(x0 + 66, y, 238, h),
                   f"Especie: {c.selected_species_name or '(ninguna)'}", "noop", disabled=True),
            Button(pygame.Rect(x0 + 312, y, w_small, h), ">", "species_next", disabled=not editing),
        ]
        y += 38
        buttons.append(
            Button(
                pygame.Rect(x0, y, 150, h),
                "Modo: Quitar" if c.mode == "remove" else "Modo: Colocar",
                "toggle_mode", disabled=not editing,
            )
        )
        buttons.append(
            Button(
                pygame.Rect(x0 + 160, y, 150, h),
                "Quitar" if c.mode == "place" else "Colocar",
                "toggle_mode", disabled=not editing,
            )
        )
        y += 38
        play_label = "Play" if c.phase == "prep" else ("Reanudar" if c.paused else "Pausa")
        buttons.append(Button(pygame.Rect(x0, y, 150, h), play_label, "play_pause"))
        buttons.append(Button(pygame.Rect(x0 + 160, y, 150, h), "Paso", "step"))
        y += 38
        for i, tps in enumerate(SPEEDS):
            buttons.append(
                Button(
                    pygame.Rect(x0 + i * 104, y, 96, h),
                    f"{tps} tps", f"speed_{tps}", active=(c.speed == tps),
                )
            )
        y += 38
        buttons.append(Button(pygame.Rect(x0, y, 310, h), "Reiniciar", "reset"))
        return buttons

    def _dispatch(self, action):
        c = self.controller
        if action == "map_prev":
            c.cycle_map(-1)
        elif action == "map_next":
            c.cycle_map(1)
        elif action == "species_prev":
            c.cycle_species(-1)
        elif action == "species_next":
            c.cycle_species(1)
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

    def handle_event(self, event):
        c = self.controller
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.running = False
            elif event.key == pygame.K_SPACE:
                c.play_pause()
            elif event.key == pygame.K_s:
                c.step()
            elif event.key == pygame.K_r:
                c.reset()
            return
        if event.type == pygame.MOUSEMOTION:
            cell = cell_at_pixel(MAP_RECT, c.world, event.pos)
            c.hover_cell = cell
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            for button in self._buttons():
                if not button.disabled and button.contains(event.pos):
                    self._dispatch(button.action)
                    return
            if MAP_RECT.collidepoint(event.pos):
                cell = cell_at_pixel(MAP_RECT, c.world, event.pos)
                if cell is not None:
                    c.click_cell(cell[0], cell[1], button=event.button)

    def draw(self):
        screen = self.screen
        c = self.controller
        screen.fill((15, 17, 22))

        header = self.title_font.render("Instinct — Simulador de Criaturas", True, (240, 240, 245))
        screen.blit(header, (20, 18))
        status = self.small_font.render(
            f"Fase: {'preparación' if c.phase == 'prep' else 'juego'}"
            f"{' (pausa)' if c.phase == 'play' and c.paused else ''}"
            f"  Tick: {c.world.tick if c.world else 0}"
            f"  Vivas: {sum(1 for cr in c.world.creatures if cr.alive) if c.world else 0}"
            f"  Velocidad: {c.speed} tps",
            True, (190, 196, 210),
        )
        screen.blit(status, (430, 24))

        self.renderer.draw_world(screen, MAP_RECT, c.world, c)

        draw_panel(screen, SIDEBAR_RECT)
        draw_panel(screen, CONTROLS_RECT)
        mouse_pos = pygame.mouse.get_pos()
        for button in self._buttons():
            draw_button(screen, self.small_font, button, mouse_pos)

        active = c.selected_creature
        if active is not None and not active.alive:
            c.selected_creature = None
            active = None

        draw_label(
            screen, self.small_font,
            "Clic izq: colocar/quitar/inspector  |  Clic der: quitar en preparación",
            (MAP_RECT.x + 4, MAP_RECT.bottom + 4),
            color=(160, 166, 178),
        )

        c.console.render(screen, CONSOLE_RECT, self.small_font)
        draw_inspector(screen, INSPECTOR_RECT, active, self.small_font, self.font)
        pygame.display.flip()

    def loop(self, clock):
        while self.running:
            dt = clock.tick(60) / 1000.0
            for event in pygame.event.get():
                self.handle_event(event)
            self.controller.update(dt)
            self.draw()


def run(argv=None):
    """Inicia la aplicación gráfica Pygame."""
    pygame.init()
    pygame.display.set_caption("Instinct")
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    clock = pygame.time.Clock()
    base_dir = "."
    seed = None
    if argv:
        args = list(argv)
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
    bundle = load_resources(base_dir)
    controller = GameController(bundle, seed=seed)
    app = GameApp(screen, controller)
    try:
        app.loop(clock)
    finally:
        pygame.quit()
    return 0
