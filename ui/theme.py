"""Tokens de diseño y layout responsive para la UI de Instinct.

Dirección visual: estación de observación naturalista / cuaderno de campo
nocturno. Tinta de bosque, paneles de musgo oscuro, texto pergamino y acentos
ámbar para acciones; serif DejaVu para títulos, sans para controles y mono para
datos de simulación.
"""

from dataclasses import dataclass

import pygame


# --------------------------------------------------------------------------
# Paleta
# --------------------------------------------------------------------------

INK = (14, 21, 18)
INK_SOFT = (18, 27, 23)
PANEL = (23, 34, 29)
PANEL_ALT = (30, 45, 37)
PANEL_HI = (39, 58, 48)
BORDER = (52, 74, 62)
GRID_LINE = (39, 55, 46)

PARCHMENT = (243, 234, 216)
SAGE = (157, 181, 164)
MUTED = (119, 140, 126)
AMBER = (217, 164, 65)
AMBER_HI = (242, 194, 103)
AMBER_DARK = (137, 98, 36)
MOSS = (111, 163, 110)
MOSS_HI = (145, 194, 141)
CORAL = (217, 120, 99)
CORAL_HI = (240, 155, 132)
WATER = (93, 154, 166)
INK_ON_ACCENT = (18, 24, 20)


# --------------------------------------------------------------------------
# Tipografía
# --------------------------------------------------------------------------

class FontBook:
    """Fuentes escaladas juntas para que ventana y pantalla completa se lean."""

    def __init__(self, scale=1.0):
        if not pygame.font.get_init():
            pygame.font.init()
        s = max(0.70, min(1.40, float(scale)))

        def font(family, size, bold=False):
            return pygame.font.SysFont(family, max(8, int(round(size))), bold=bold)

        self.title = font("DejaVu Serif", 28 * s, bold=True)
        self.section = font("DejaVu Serif", 18 * s, bold=True)
        self.map_title = font("DejaVu Serif", 16 * s, bold=True)
        self.body = font("DejaVu Sans", 14 * s)
        self.body_bold = font("DejaVu Sans", 13 * s, bold=True)
        self.button = font("DejaVu Sans", 12 * s, bold=True)
        self.small = font("DejaVu Sans", 11 * s)
        self.tiny = font("DejaVu Sans", 10 * s)
        self.mono = font("DejaVu Sans Mono", 13 * s)
        self.mono_small = font("DejaVu Sans Mono", 11 * s)
        self.stat = font("DejaVu Sans Mono", 12 * s, bold=True)
        self.map_glyph = font("DejaVu Sans", 12 * s, bold=True)
        self.map_bubble = font("DejaVu Sans", 10 * s)


# --------------------------------------------------------------------------
# Layout responsive
# --------------------------------------------------------------------------

@dataclass
class Layout:
    width: int
    height: int
    scale: float
    margin: int
    gap: int
    header: pygame.Rect
    map_panel: pygame.Rect
    map_header: pygame.Rect
    map_canvas: pygame.Rect
    map_footer: pygame.Rect
    sidebar: pygame.Rect
    controls: pygame.Rect
    console: pygame.Rect
    inspector: pygame.Rect


def compute_layout(width, height):
    """Calcula el layout adaptable a ventana, resize y pantalla completa."""
    width = max(640, int(width))
    height = max(480, int(height))
    scale = max(0.72, min(1.35, min(width / 1240.0, height / 820.0)))
    margin = max(10, int(round(22 * scale)))
    gap = max(8, int(round(14 * scale)))

    header_h = max(50, min(82, int(round(68 * scale))))
    header = pygame.Rect(0, 0, width, header_h)

    content_y = header_h + margin
    content_h = max(160, height - content_y - margin)
    sidebar_w = int(round(max(286, min(420, width * 0.31))))
    left_w = max(260, width - 2 * margin - sidebar_w - gap)
    map_panel = pygame.Rect(margin, content_y, left_w, content_h)
    sidebar = pygame.Rect(margin + left_w + gap, content_y, sidebar_w, content_h)

    # Interior del panel de mapa: cabecera, canvas y pie de pistas.
    map_head_h = max(30, int(round(42 * scale)))
    pad_in = max(8, int(round(12 * scale)))
    footer_h = max(20, int(round(27 * scale)))
    map_header = pygame.Rect(map_panel.x, map_panel.y, map_panel.w, map_head_h)
    footer_y = map_panel.bottom - footer_h - max(4, int(round(7 * scale)))
    map_footer = pygame.Rect(
        map_panel.x + pad_in, footer_y, max(20, map_panel.w - 2 * pad_in), footer_h
    )
    canvas_y = map_panel.y + map_head_h + max(4, int(round(6 * scale)))
    canvas_bottom = footer_y - max(4, int(round(5 * scale)))
    map_canvas = pygame.Rect(
        map_panel.x + pad_in,
        canvas_y,
        max(40, map_panel.w - 2 * pad_in),
        max(40, canvas_bottom - canvas_y),
    )

    # Interior del sidebar: controles + registro flexible + ficha.
    inner_gap = max(8, int(round(10 * scale)))
    controls_h = int(round(336 * scale))
    inspector_h = int(round(170 * scale))
    min_log = max(64, int(round(76 * scale)))
    available = content_h - 2 * inner_gap
    if controls_h + inspector_h + min_log > available:
        # Ventanas muy bajas: cedemos altura proporcional a controles/ficha.
        factor = max(0.55, (available - min_log) / max(1, controls_h + inspector_h))
        controls_h = int(controls_h * factor)
        inspector_h = int(inspector_h * factor)
    console_h = max(48, content_h - controls_h - inspector_h - 2 * inner_gap)

    controls = pygame.Rect(sidebar.x, sidebar.y, sidebar.w, controls_h)
    console = pygame.Rect(sidebar.x, controls.bottom + inner_gap, sidebar.w, console_h)
    inspector = pygame.Rect(
        sidebar.x, console.bottom + inner_gap, sidebar.w, inspector_h
    )
    return Layout(
        width=width,
        height=height,
        scale=scale,
        margin=margin,
        gap=gap,
        header=header,
        map_panel=map_panel,
        map_header=map_header,
        map_canvas=map_canvas,
        map_footer=map_footer,
        sidebar=sidebar,
        controls=controls,
        console=console,
        inspector=inspector,
    )


# --------------------------------------------------------------------------
# Utilidades de dibujo
# --------------------------------------------------------------------------

def mix_color(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def truncate(font, text, max_width, ellipsis="…"):
    text = str(text)
    if font.size(text)[0] <= max_width:
        return text
    result = text
    while result and font.size(result + ellipsis)[0] > max_width:
        result = result[:-1]
    return result + ellipsis if result else ellipsis


def draw_panel(surface, rect, fill=PANEL, border=BORDER, radius=10, width=1):
    radius = max(0, min(radius, rect.w // 2, rect.h // 2))
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border is not None:
        pygame.draw.rect(surface, border, rect, width, border_radius=radius)


def draw_text(surface, font, text, pos, color=PARCHMENT, anchor="topleft"):
    img = font.render(str(text), True, color)
    rect = img.get_rect(**{anchor: pos})
    surface.blit(img, rect)
    return rect


def draw_truncated(surface, font, text, x, y, max_width, color=PARCHMENT, anchor_y="top"):
    shown = truncate(font, text, max_width)
    img = font.render(shown, True, color)
    if anchor_y == "center":
        surface.blit(img, (x, y - img.get_height() // 2))
    elif anchor_y == "bottom":
        surface.blit(img, (x, y - img.get_height()))
    else:
        surface.blit(img, (x, y))
    return img


def draw_pill(surface, font, text, pos, bg=PANEL_ALT, fg=PARCHMENT, border=BORDER,
              pad_x=10, pad_y=4, dot=None):
    """Dibuja una píldora de estado; pos puede ser (x, y) centro-izquierda."""
    img = font.render(str(text), True, fg)
    dot_space = 12 if dot is not None else 0
    w = img.get_width() + pad_x * 2 + dot_space
    h = max(img.get_height() + pad_y * 2, 28)
    rect = pygame.Rect(pos[0], int(pos[1] - h // 2), w, h)
    draw_panel(surface, rect, fill=bg, border=border, radius=h // 2)
    if dot is not None:
        pygame.draw.circle(
            surface, dot, (rect.x + pad_x + 3, rect.centery), 4
        )
        surface.blit(img, (rect.x + pad_x + dot_space, rect.centery - img.get_height() // 2))
    else:
        surface.blit(img, (rect.x + pad_x, rect.centery - img.get_height() // 2))
    return rect


def draw_field(surface, rect, caption, value, fonts, disabled=False,
               dropdown=False, open=False, hovered=False):
    """Campo de selección/valor con etiqueta pequeña y valor legible.

    Con `dropdown=True` dibuja una flecha indicando que se despliega al hacer clic.
    """
    fill = INK_SOFT if disabled else (PANEL_HI if (hovered or open) else PANEL_ALT)
    border = BORDER if disabled else (AMBER_HI if open else (AMBER if hovered else BORDER))
    draw_panel(surface, rect, fill=fill, border=border, radius=6)
    pad_x = 10
    right_reserve = 0
    if dropdown and not disabled:
        right_reserve = max(18, int(rect.h * 0.42))
        cx = rect.right - max(12, int(rect.h * 0.30))
        cy = rect.centery
        half = max(3, int(rect.h * 0.09))
        color = AMBER_HI if open else SAGE
        if open:
            # flecha hacia arriba cuando está abierto
            pygame.draw.lines(
                surface, color, False,
                [(cx - half, cy + half // 2), (cx, cy - half // 2), (cx + half, cy + half // 2)],
                1,
            )
        else:
            pygame.draw.lines(
                surface, color, False,
                [(cx - half, cy - half // 2), (cx, cy + half // 2), (cx + half, cy - half // 2)],
                1,
            )
    cap_y = rect.y + max(3, int(rect.h * 0.10))
    draw_truncated(
        surface, fonts.tiny, caption, rect.x + pad_x, cap_y,
        max(20, rect.w - pad_x * 2),
        color=MUTED if disabled else SAGE,
    )
    value_color = MUTED if disabled else PARCHMENT
    value_y = rect.y + rect.h - max(4, int(rect.h * 0.13))
    draw_truncated(
        surface, fonts.body, value, rect.x + pad_x, value_y,
        max(20, rect.w - pad_x * 2 - right_reserve),
        color=value_color, anchor_y="bottom",
    )


def draw_divider(surface, x1, x2, y, color=GRID_LINE):
    pygame.draw.line(surface, color, (int(x1), int(y)), (int(x2), int(y)), 1)
