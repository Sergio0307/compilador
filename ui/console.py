"""Consola/registro de eventos de la UI (carga, say, roar, nacimientos, muertes)."""

from collections import deque

import pygame

from ui.theme import (
    AMBER, BORDER, CORAL, MUTED, PANEL, PARCHMENT, SAGE, draw_panel,
)

MAX_WORLD_LINES = 2000

EVENT_VERBS = {
    "dice": "dice",
    "rugido": "ruge",
    "muerte": "muere",
    "nacimiento": "nace en",
}


class LogConsole:
    """Acumula errores de carga y eventos del mundo para mostrarlos en pantalla."""

    def __init__(self):
        self.load_lines = []
        self.world_lines = deque(maxlen=MAX_WORLD_LINES)
        self._world_index = 0

    def add_error(self, message):
        text = str(message)
        for line in text.splitlines() or [""]:
            self.load_lines.append(f"[carga] {line}")

    def add_info(self, message):
        for line in str(message).splitlines() or [""]:
            self.world_lines.append(f"[ui] {line}")

    def sync_world(self, world):
        """Incorpora eventos nuevos de `world.log` sin duplicar."""
        if world is None:
            return
        if hasattr(world, "log_entries_since"):
            entries, self._world_index = world.log_entries_since(self._world_index)
        else:
            entries = world.log[self._world_index:]
            self._world_index = len(world.log)
        for kind, tick, name, value in entries:
            verb = EVENT_VERBS.get(kind, kind)
            self.world_lines.append(f"[t{tick}] {name} {verb}: {value}")

    def reset_world(self):
        """Limpia solo los eventos de simulación; conserva errores de carga."""
        self.world_lines = deque(maxlen=MAX_WORLD_LINES)
        self._world_index = 0

    @property
    def all_lines(self):
        return self.load_lines + list(self.world_lines)

    @staticmethod
    def _line_color(line):
        if line.startswith("[carga]") or "muere" in line or "ictus" in line:
            return CORAL
        if line.startswith("[ui]") or "ruge" in line:
            return AMBER
        if "nace" in line:
            return SAGE
        return PARCHMENT

    def render(self, surface, rect, font, title_font=None, mono_font=None):
        """Dibuja el registro dentro de `rect` (últimas líneas visibles)."""
        draw_panel(surface, rect, fill=PANEL, border=BORDER, radius=10)
        title_font = title_font or font
        body_font = mono_font or font
        pad = max(8, int(rect.h * 0.06))
        title = title_font.render("Registro", True, PARCHMENT)
        surface.blit(title, (rect.x + pad, rect.y + max(5, pad - 2)))

        line_height = body_font.get_linesize() + 1
        top = rect.y + max(5, pad - 2) + title.get_height() + max(4, pad // 2)
        max_lines = max(0, (rect.bottom - top - pad) // line_height)
        lines = self.all_lines[-max_lines:] if max_lines else []

        if not lines:
            msg = body_font.render("Sin eventos todavía", True, MUTED)
            surface.blit(msg, (rect.x + pad, top))
            return

        y = top
        for line in lines:
            shown = _truncate(body_font, line, rect.width - pad * 2)
            img = body_font.render(shown, True, self._line_color(line))
            surface.blit(img, (rect.x + pad, y))
            y += line_height


def _truncate(font, text, max_width):
    if font.size(text)[0] <= max_width:
        return text
    ellipsis = "…"
    result = text
    while result and font.size(result + ellipsis)[0] > max_width:
        result = result[:-1]
    return result + ellipsis if result else ellipsis
