"""Consola/registro de eventos de la UI (carga, say, roar, nacimientos, muertes)."""

import pygame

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
        self.world_lines = []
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
        for kind, tick, name, value in world.log[self._world_index:]:
            verb = EVENT_VERBS.get(kind, kind)
            self.world_lines.append(f"[t{tick}] {name} {verb}: {value}")
        self._world_index = len(world.log)

    def reset_world(self):
        """Limpia solo los eventos de simulación; conserva errores de carga."""
        self.world_lines = []
        self._world_index = 0

    @property
    def all_lines(self):
        return self.load_lines + self.world_lines

    def render(self, surface, rect, font):
        """Dibuja el registro dentro de `rect` (últimas líneas visibles)."""
        pygame.draw.rect(surface, (24, 26, 32), rect, border_radius=6)
        pygame.draw.rect(surface, (70, 76, 90), rect, 1, border_radius=6)
        title = font.render("Registro", True, (230, 230, 235))
        surface.blit(title, (rect.x + 8, rect.y + 6))

        line_height = font.get_linesize()
        top = rect.y + 6 + line_height + 2
        max_lines = max(0, (rect.bottom - top - 6) // line_height)
        lines = self.all_lines[-max_lines:] if max_lines else []

        y = top
        for line in lines:
            shown = _truncate(font, line, rect.width - 16)
            color = (240, 170, 170) if line.startswith("[carga]") else (210, 214, 220)
            surface.blit(font.render(shown, True, color), (rect.x + 8, y))
            y += line_height


def _truncate(font, text, max_width):
    if font.size(text)[0] <= max_width:
        return text
    ellipsis = "…"
    result = text
    while result and font.size(result + ellipsis)[0] > max_width:
        result = result[:-1]
    return result + ellipsis if result else ellipsis
