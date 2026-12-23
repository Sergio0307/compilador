"""Controles y botones simples para la fase de preparación/tiempo."""

from dataclasses import dataclass

import pygame


@dataclass
class Button:
    rect: pygame.Rect
    label: str
    action: str
    active: bool = False
    disabled: bool = False

    def contains(self, pos):
        return self.rect.collidepoint(pos)


def draw_button(surface, font, button, mouse_pos=None):
    """Dibuja un botón con estado activo/deshabilitado/hover."""
    if button.disabled:
        bg, border, fg = (48, 50, 58), (65, 68, 78), (120, 124, 132)
    elif button.active:
        bg, border, fg = (45, 110, 170), (120, 190, 245), (250, 252, 255)
    elif mouse_pos is not None and button.rect.collidepoint(mouse_pos):
        bg, border, fg = (62, 68, 82), (130, 165, 205), (245, 245, 250)
    else:
        bg, border, fg = (42, 46, 56), (95, 102, 118), (230, 232, 238)

    pygame.draw.rect(surface, bg, button.rect, border_radius=6)
    pygame.draw.rect(surface, border, button.rect, 1, border_radius=6)
    text = font.render(button.label, True, fg)
    text_rect = text.get_rect(center=button.rect.center)
    surface.blit(text, text_rect)


def draw_panel(surface, rect):
    pygame.draw.rect(surface, (22, 24, 30), rect, border_radius=8)
    pygame.draw.rect(surface, (70, 76, 90), rect, 1, border_radius=8)


def draw_label(surface, font, text, pos, color=(225, 228, 235)):
    surface.blit(font.render(text, True, color), pos)
