"""Botones y controles de la interfaz (tema de cuaderno de campo)."""

from dataclasses import dataclass

import pygame

from ui import theme
from ui.theme import (
    AMBER, AMBER_HI, BORDER, CORAL, CORAL_HI, INK_ON_ACCENT,
    MUTED, PANEL, PANEL_ALT, PANEL_HI, PARCHMENT, SAGE,
)


@dataclass
class Button:
    rect: pygame.Rect
    label: str
    action: str
    active: bool = False
    disabled: bool = False
    kind: str = "secondary"       # secondary | primary | danger | ghost
    icon: str = ""                # play | pause | step | fullscreen | window

    def contains(self, pos):
        return self.rect.collidepoint(pos)


def _draw_icon(surface, icon, area, color):
    """Iconos geométricos simples dibujados con primitivas (sin emojis)."""
    if not icon or area.w <= 2 or area.h <= 2:
        return
    x, y, w, h = area
    cx, cy = x + w // 2, y + h // 2
    pad = max(1, min(w, h) // 6)
    if icon == "play":
        pygame.draw.polygon(
            surface, color,
            [(x + pad, y + pad), (x + w - pad, cy), (x + pad, y + h - pad)],
        )
    elif icon == "pause":
        bar_w = max(2, w // 4)
        gap = max(2, w // 5)
        pygame.draw.rect(surface, color, (cx - gap - bar_w, y + pad, bar_w, h - pad * 2))
        pygame.draw.rect(surface, color, (cx + gap, y + pad, bar_w, h - pad * 2))
    elif icon == "step":
        pygame.draw.polygon(
            surface, color,
            [(x + pad, y + pad), (cx - 1, cy), (x + pad, y + h - pad)],
        )
        pygame.draw.rect(
            surface, color,
            (x + w - pad - max(2, w // 6), y + pad, max(2, w // 6), h - pad * 2),
        )
    elif icon in ("fullscreen", "window"):
        corner = max(3, min(w, h) // 4)
        lw = max(1, min(w, h) // 10)
        left, top = x + pad, y + pad
        right, bottom = x + w - pad, y + h - pad
        if icon == "fullscreen":
            # Cuatro esquinas expandidas
            for sx, sy, dx, dy in (
                (left, top, 1, 1), (right, top, -1, 1),
                (left, bottom, 1, -1), (right, bottom, -1, -1),
            ):
                pygame.draw.line(surface, color, (sx, sy), (sx + dx * corner, sy), lw)
                pygame.draw.line(surface, color, (sx, sy), (sx, sy + dy * corner), lw)
        else:
            pygame.draw.rect(surface, color, (left, top, right - left, bottom - top), lw)


def draw_button(surface, font, button, mouse_pos=None):
    """Dibuja un botón con estados normal/hover/activo/deshabilitado."""
    if button.disabled:
        bg, border, fg = theme.PANEL, BORDER, MUTED
    elif button.active:
        if button.kind == "danger":
            bg, border, fg = CORAL, CORAL_HI, INK_ON_ACCENT
        else:
            bg, border, fg = AMBER, AMBER_HI, INK_ON_ACCENT
    elif button.kind == "primary":
        hovered = mouse_pos is not None and button.rect.collidepoint(mouse_pos)
        bg = AMBER_HI if hovered else AMBER
        border, fg = AMBER_HI, INK_ON_ACCENT
    elif button.kind == "danger":
        hovered = mouse_pos is not None and button.rect.collidepoint(mouse_pos)
        bg = theme.mix_color(PANEL_HI, CORAL, 0.22 if hovered else 0.12)
        border, fg = CORAL_HI if hovered else CORAL, CORAL_HI
    elif button.kind == "ghost":
        hovered = mouse_pos is not None and button.rect.collidepoint(mouse_pos)
        bg = PANEL_HI if hovered else PANEL_ALT
        border, fg = BORDER, PARCHMENT
    else:
        hovered = mouse_pos is not None and button.rect.collidepoint(mouse_pos)
        bg = PANEL_HI if hovered else PANEL_ALT
        border = SAGE if hovered else BORDER
        fg = PARCHMENT

    radius = max(4, min(7, button.rect.h // 4))
    pygame.draw.rect(surface, bg, button.rect, border_radius=radius)
    pygame.draw.rect(surface, border, button.rect, 1, border_radius=radius)
    if not button.disabled and not button.active:
        # Brillo superior muy sutil para dar relieve de instrumento
        pygame.draw.line(
            surface,
            theme.mix_color(bg, PARCHMENT, 0.12),
            (button.rect.x + radius, button.rect.y + 1),
            (button.rect.right - radius, button.rect.y + 1),
            1,
        )

    text = font.render(str(button.label), True, fg)
    icon_size = max(0, int(button.rect.h * 0.38)) if button.icon else 0
    gap = max(4, icon_size // 3) if icon_size else 0
    total = icon_size + gap + text.get_width()
    start_x = button.rect.centerx - total // 2
    if icon_size:
        icon_area = pygame.Rect(
            start_x,
            button.rect.centery - icon_size // 2,
            icon_size,
            icon_size,
        )
        _draw_icon(surface, button.icon, icon_area, fg)
    text_rect = text.get_rect(
        midleft=(start_x + icon_size + gap, button.rect.centery)
    )
    surface.blit(text, text_rect)


def draw_panel(surface, rect, *args, **kwargs):
    """Compatibilidad con la API anterior de editor."""
    return theme.draw_panel(surface, rect, *args, **kwargs)


def draw_label(surface, font, text, pos, color=PARCHMENT):
    surface.blit(font.render(str(text), True, color), pos)
