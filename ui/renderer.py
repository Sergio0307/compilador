"""Renderizador del mundo sobre una superficie de Pygame."""

import pygame

from world.world import World


# Colores conocidos de la temática base; cualquier otro nombre usa un color
# determinístico derivado del nombre (no hace falta que la UI conozca de antemano
# los terrenos/objetos que definan los estudiantes).
TERRAIN_COLORS = {
    "Grass": (74, 130, 66),
    "Rock": (105, 108, 115),
    "Water": (52, 112, 168),
    "Lava": (190, 72, 32),
    "Sand": (196, 178, 112),
}
OBJECT_COLORS = {
    "Rock": (120, 122, 130),
    "Tree": (40, 95, 48),
    "Wall": (145, 135, 120),
}
FACTION_PALETTE = [
    (232, 90, 90),
    (90, 150, 232),
    (232, 190, 80),
    (170, 110, 220),
    (90, 200, 150),
    (230, 130, 60),
]


def _stable_color(text, salt=0):
    value = sum((ord(ch) + 1) * (idx + 1) for idx, ch in enumerate(text))
    value = value * 31 + salt * 97
    return (
        50 + (value % 140),
        55 + ((value // 7) % 140),
        60 + ((value // 19) % 140),
    )


def terrain_color(name):
    if name in TERRAIN_COLORS:
        return TERRAIN_COLORS[name]
    return _stable_color(name or "?", salt=1)


def object_color(name):
    if name in OBJECT_COLORS:
        return OBJECT_COLORS[name]
    return _stable_color(name or "?", salt=3)


def faction_color(faction):
    if not faction:
        return (180, 180, 190)
    value = sum(ord(ch) * (i + 1) for i, ch in enumerate(str(faction)))
    return FACTION_PALETTE[value % len(FACTION_PALETTE)]


def map_metrics(map_rect, world):
    """Devuelve (cell_size, origin_x, origin_y) para dibujar la rejilla."""
    if world is None or world.width <= 0 or world.height <= 0:
        return 1, map_rect.x, map_rect.y
    cell = max(1, min(map_rect.width // world.width, map_rect.height // world.height))
    grid_w = cell * world.width
    grid_h = cell * world.height
    origin_x = map_rect.x + (map_rect.width - grid_w) // 2
    origin_y = map_rect.y + (map_rect.height - grid_h) // 2
    return cell, origin_x, origin_y


def cell_at_pixel(map_rect, world, pos):
    """Convierte una posición de pantalla a casilla (x, y), o None."""
    if world is None or not map_rect.collidepoint(pos):
        return None
    cell, ox, oy = map_metrics(map_rect, world)
    px, py = pos
    if px < ox or py < oy:
        return None
    x = (px - ox) // cell
    y = (py - oy) // cell
    if 0 <= x < world.width and 0 <= y < world.height:
        return int(x), int(y)
    return None


class WorldRenderer:
    def __init__(self):
        if not pygame.font.get_init():
            pygame.font.init()
        self.font = pygame.font.Font(None, 16)
        self.small = pygame.font.Font(None, 13)

    def draw_world(self, surface, rect, world, controller=None):
        pygame.draw.rect(surface, (18, 20, 25), rect)
        pygame.draw.rect(surface, (70, 76, 90), rect, 1)
        if world is None:
            msg = self.font.render("Sin mapa cargado", True, (200, 200, 210))
            surface.blit(msg, msg.get_rect(center=rect.center))
            return

        cell, ox, oy = map_metrics(rect, world)
        hover = getattr(controller, "hover_cell", None) if controller else None
        selected = getattr(controller, "selected_creature", None) if controller else None

        for y in range(world.height):
            for x in range(world.width):
                cell_rect = pygame.Rect(ox + x * cell, oy + y * cell, cell, cell)
                t_name = world.terrain.terrain_name_at(x, y) or "?"
                pygame.draw.rect(surface, terrain_color(t_name), cell_rect)

                o_name = world.terrain.object_name_at(x, y)
                if o_name is not None:
                    inset = max(1, cell // 6)
                    obj_rect = cell_rect.inflate(-inset * 2, -inset * 2)
                    pygame.draw.rect(surface, object_color(o_name), obj_rect, border_radius=3)
                    pygame.draw.rect(surface, (30, 32, 36), obj_rect, 1, border_radius=3)
                    if cell >= 14:
                        glyph = self.small.render((o_name or "#")[:1], True, (245, 245, 245))
                        surface.blit(glyph, glyph.get_rect(center=cell_rect.center))

                pygame.draw.rect(surface, (40, 44, 52), cell_rect, 1)

        for creature in world.creatures:
            if not creature.alive:
                continue
            cx = ox + creature.x * cell + cell // 2
            cy = oy + creature.y * cell + cell // 2
            radius = max(3, int(cell * 0.34))
            color = faction_color(creature.faction)
            pygame.draw.circle(surface, color, (cx, cy), radius)
            pygame.draw.circle(surface, (20, 22, 26), (cx, cy), radius, 1)
            if cell >= 14:
                glyph = self.small.render((creature.species or "?")[:1], True, (255, 255, 255))
                surface.blit(glyph, glyph.get_rect(center=(cx, cy)))

            # Barra de vida encima de la criatura
            if cell >= 12 and creature.max_health > 0:
                ratio = max(0.0, min(1.0, creature.health / creature.max_health))
                bar_w = max(4, cell - 6)
                bar_rect = pygame.Rect(ox + creature.x * cell + 3, oy + creature.y * cell + 1, bar_w, 3)
                pygame.draw.rect(surface, (30, 30, 34), bar_rect)
                pygame.draw.rect(
                    surface, (90, 220, 110),
                    pygame.Rect(bar_rect.x, bar_rect.y, int(bar_w * ratio), bar_rect.height),
                )

            if creature is selected:
                pygame.draw.circle(surface, (255, 255, 255), (cx, cy), radius + 2, 2)

        if hover is not None:
            hx, hy = hover
            if world.terrain.in_bounds(hx, hy):
                cell_rect = pygame.Rect(ox + hx * cell, oy + hy * cell, cell, cell)
                pygame.draw.rect(surface, (255, 235, 120), cell_rect, 2)

        # Rugidos del tick anterior/actual como burbuja simple sobre la casilla
        if cell >= 12:
            for tick, rx, ry, value in getattr(world, "roars", []):
                if tick < world.tick - 1:
                    continue
                text = str(value)
                shown = text if len(text) <= 18 else text[:17] + "…"
                label = self.small.render(f'"{shown}"', True, (255, 255, 255))
                bx = ox + rx * cell
                by = max(rect.y + 2, oy + ry * cell - label.get_height() - 4)
                bubble = label.get_rect(topleft=(bx, by)).inflate(6, 2)
                bubble.clamp_ip(rect)
                pygame.draw.rect(surface, (35, 35, 42, 220), bubble, border_radius=4)
                pygame.draw.rect(surface, (235, 210, 120), bubble, 1, border_radius=4)
                surface.blit(label, (bubble.x + 3, bubble.y + 1))
