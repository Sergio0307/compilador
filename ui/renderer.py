"""Renderizador del mundo sobre una superficie de Pygame (placa de campo)."""

import pygame

from ui.theme import (
    AMBER, AMBER_HI, BORDER, CORAL, FontBook, GRID_LINE, INK, MOSS,
    PARCHMENT,
)


# Colores naturales por nombre conocido; cualquier nombre desconocido usa un
# color determinístico derivado del nombre (no se depende de una lista fija).
TERRAIN_COLORS = {
    "Grass": (72, 108, 76),
    "Rock": (100, 106, 102),
    "Water": (48, 94, 110),
    "Lava": (166, 76, 48),
    "Sand": (184, 160, 108),
}
OBJECT_COLORS = {
    "Rock": (120, 127, 124),
    "Tree": (45, 95, 60),
    "Wall": (148, 136, 116),
}
FACTION_PALETTE = [
    (214, 118, 94),
    (90, 150, 164),
    (221, 170, 86),
    (159, 124, 190),
    (120, 170, 128),
    (214, 154, 96),
]


def _stable_color(text, salt=0):
    value = sum((ord(ch) + 1) * (idx + 1) for idx, ch in enumerate(text))
    value = value * 31 + salt * 97
    return (
        54 + (value % 120),
        62 + ((value // 7) % 110),
        64 + ((value // 19) % 100),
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
        return (166, 176, 166)
    value = sum(ord(ch) * (i + 1) for i, ch in enumerate(str(faction)))
    return FACTION_PALETTE[value % len(FACTION_PALETTE)]


def map_metrics(map_rect, world):
    """Devuelve (cell_size, origin_x, origin_y) para dibujar la rejilla.

    Si el mapa es más grande que el área visible, la rejilla se ancla a la
    esquina superior izquierda y se recorta al rect (evita desplazamientos
    negativos y rectángulos inválidos).
    """
    if world is None or world.width <= 0 or world.height <= 0:
        return 1, map_rect.x, map_rect.y
    cell = max(1, min(map_rect.width // world.width, map_rect.height // world.height))
    grid_w = cell * world.width
    grid_h = cell * world.height
    if grid_w <= map_rect.width:
        origin_x = map_rect.x + (map_rect.width - grid_w) // 2
    else:
        origin_x = map_rect.x
    if grid_h <= map_rect.height:
        origin_y = map_rect.y + (map_rect.height - grid_h) // 2
    else:
        origin_y = map_rect.y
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
    def __init__(self, fonts=None):
        self.fonts = fonts or FontBook(1.0)

    def draw_world(self, surface, rect, world, controller=None):
        pygame.draw.rect(surface, INK, rect, border_radius=8)
        pygame.draw.rect(surface, BORDER, rect, 1, border_radius=8)
        if world is None:
            msg = self.fonts.map_title.render("Sin mapa cargado", True, PARCHMENT)
            sub = self.fonts.small.render(
                "Carga un archivo .map en maps/ para comenzar", True, (157, 181, 164)
            )
            surface.blit(msg, msg.get_rect(center=(rect.centerx, rect.centery - 10)))
            surface.blit(sub, sub.get_rect(center=(rect.centerx, rect.centery + 14)))
            return

        previous_clip = surface.get_clip()
        surface.set_clip(rect)
        try:
            self._draw_world_contents(surface, rect, world, controller)
        finally:
            surface.set_clip(previous_clip)

    def _draw_world_contents(self, surface, rect, world, controller=None):
        cell, ox, oy = map_metrics(rect, world)
        hover = getattr(controller, "hover_cell", None) if controller else None
        selected = getattr(controller, "selected_creature", None) if controller else None
        # Fondo de papel de campo: retícula tenue para que el mapa no flote en vacío
        step = max(24, min(40, min(rect.w, rect.h) // 18))
        paper_grid = (21, 32, 27)
        for gx in range(rect.x + step, rect.right, step):
            pygame.draw.line(surface, paper_grid, (gx, rect.y), (gx, rect.bottom), 1)
        for gy in range(rect.y + step, rect.bottom, step):
            pygame.draw.line(surface, paper_grid, (rect.x, gy), (rect.right, gy), 1)

        grid_rect = pygame.Rect(ox, oy, cell * world.width, cell * world.height)
        grid_bg = grid_rect.clip(rect)
        # Sombra sutil y placa de terreno
        shadow = grid_rect.move(5, 6).clip(rect)
        if shadow.w > 0 and shadow.h > 0:
            pygame.draw.rect(surface, (8, 13, 11), shadow, border_radius=4)
        pygame.draw.rect(surface, (18, 28, 23), grid_bg, border_radius=3)

        for y in range(world.height):
            for x in range(world.width):
                cell_rect = pygame.Rect(ox + x * cell, oy + y * cell, cell, cell)
                if not cell_rect.colliderect(rect):
                    continue
                t_name = world.terrain.terrain_name_at(x, y) or "?"
                pygame.draw.rect(surface, terrain_color(t_name), cell_rect)
                # Sutil variación interior para dar textura de placa grabada
                if cell >= 16:
                    inner = cell_rect.inflate(-6, -6)
                    shade = pygame.Surface((inner.w, inner.h), pygame.SRCALPHA)
                    shade.fill((255, 255, 255, 10))
                    surface.blit(shade, inner)

                o_name = world.terrain.object_name_at(x, y)
                if o_name is not None:
                    if cell >= 6:
                        inset = max(1, cell // 6)
                        obj_rect = cell_rect.inflate(-inset * 2, -inset * 2)
                        if obj_rect.width < 1 or obj_rect.height < 1:
                            obj_rect = cell_rect.copy()
                    else:
                        obj_rect = cell_rect.copy()
                    radius = max(1, min(6, cell // 4))
                    pygame.draw.rect(surface, object_color(o_name), obj_rect, border_radius=radius)
                    pygame.draw.rect(surface, INK, obj_rect, 1, border_radius=radius)
                    # Brillo superior del objeto
                    if obj_rect.height >= 4:
                        pygame.draw.line(
                            surface, (220, 228, 218),
                            (obj_rect.x + 2, obj_rect.y + 1),
                            (obj_rect.right - 2, obj_rect.y + 1), 1,
                        )
                    if cell >= 15:
                        glyph = self.fonts.map_glyph.render(
                            (o_name or "#")[:1], True, PARCHMENT
                        )
                        surface.blit(glyph, glyph.get_rect(center=cell_rect.center))

                if cell >= 7:
                    pygame.draw.rect(surface, GRID_LINE, cell_rect, 1)

        pygame.draw.rect(surface, BORDER, grid_rect.clip(rect), 1, border_radius=3)

        for creature in world.creatures:
            if not creature.alive:
                continue
            cx = ox + creature.x * cell + cell // 2
            cy = oy + creature.y * cell + cell // 2
            if not rect.collidepoint(cx, cy):
                # Puede estar en el borde del rect; el clip lo recorta igual.
                if not (rect.x <= cx <= rect.right and rect.y <= cy <= rect.bottom):
                    continue
            radius = max(3, int(cell * 0.33))
            color = faction_color(creature.faction)
            # Sombra
            pygame.draw.circle(surface, (16, 24, 20), (cx + 1, cy + 1), radius + 1)
            pygame.draw.circle(surface, color, (cx, cy), radius)
            pygame.draw.circle(surface, PARCHMENT, (cx, cy), radius, 1 if cell >= 14 else 0)
            if cell >= 15:
                # Un pequeño brillo superior
                pygame.draw.circle(
                    surface, (255, 255, 255), (cx - radius // 3, cy - radius // 3),
                    max(1, radius // 4), 1,
                )
                glyph = self.fonts.map_glyph.render(
                    (creature.species or "?")[:1], True, INK
                )
                surface.blit(glyph, glyph.get_rect(center=(cx, cy)))

            # Barra de vida (sin tope máximo: referencia crece con la vida actual)
            reference = max(creature.max_health, creature.health, 1)
            if cell >= 14:
                ratio = max(0.0, min(1.0, creature.health / reference))
                bar_w = max(6, cell - 8)
                bar_rect = pygame.Rect(
                    ox + creature.x * cell + 4, oy + creature.y * cell + 2, bar_w, 3
                )
                pygame.draw.rect(surface, INK, bar_rect)
                fill_color = CORAL if ratio < 0.30 else MOSS
                pygame.draw.rect(
                    surface, fill_color,
                    pygame.Rect(bar_rect.x, bar_rect.y, max(1, int(bar_w * ratio)), 3),
                )

            if creature is selected:
                pygame.draw.circle(surface, AMBER_HI, (cx, cy), radius + 3, 2)

        if hover is not None:
            hx, hy = hover
            if world.terrain.in_bounds(hx, hy):
                cell_rect = pygame.Rect(ox + hx * cell, oy + hy * cell, cell, cell)
                width = max(1, min(3, cell // 14 + 1))
                pygame.draw.rect(surface, AMBER_HI, cell_rect, width, border_radius=2)
                pygame.draw.rect(
                    surface, AMBER, cell_rect.inflate(-width * 2, -width * 2), 1,
                    border_radius=1,
                )

        # Rugidos del tick anterior/actual como burbuja de pergamino
        if cell >= 11:
            for tick, rx, ry, value in getattr(world, "roars", []):
                if tick < world.tick - 1:
                    continue
                text = str(value)
                shown = text if len(text) <= 18 else text[:17] + "…"
                label = self.fonts.map_bubble.render(f"“{shown}”", True, INK)
                bx = ox + rx * cell
                by = max(rect.y + 3, oy + ry * cell - label.get_height() - 8)
                bubble = label.get_rect(topleft=(bx, by)).inflate(8, 4)
                bubble.clamp_ip(rect.inflate(-4, -4))
                pygame.draw.rect(surface, PARCHMENT, bubble, border_radius=5)
                pygame.draw.rect(surface, AMBER, bubble, 1, border_radius=5)
                surface.blit(label, (bubble.x + 4, bubble.y + 2))
