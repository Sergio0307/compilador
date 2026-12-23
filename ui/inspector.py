"""Inspector simple de criatura para la UI (opcional, pero útil en defensa)."""

import pygame


def _instruction_summary(creature):
    state = getattr(creature, "execution", None)
    if state is None:
        return "sin ejecución"
    program = state.program
    pc = state.pc
    if 0 <= pc < len(program.instructions):
        instr = program.instructions[pc]
        name = instr.__class__.__name__
        if hasattr(instr, "name"):
            name += f"({instr.name})"
        elif hasattr(instr, "label"):
            name += f"({instr.label})"
        return f"pc={pc} {name}"
    return f"pc={pc} (fin/envolverá a start)"


def draw_inspector(surface, rect, creature, font, title_font):
    """Dibuja los datos de `creature` (o un mensaje si no hay selección)."""
    pygame.draw.rect(surface, (22, 24, 30), rect, border_radius=6)
    pygame.draw.rect(surface, (70, 76, 90), rect, 1, border_radius=6)
    surface.blit(title_font.render("Inspector", True, (230, 230, 235)), (rect.x + 8, rect.y + 6))

    y = rect.y + 6 + title_font.get_linesize() + 2
    line_h = font.get_linesize()
    max_y = rect.bottom - 6

    def emit(text, color=(215, 218, 225)):
        nonlocal y
        if y + line_h > max_y:
            return
        surface.blit(font.render(text, True, color), (rect.x + 8, y))
        y += line_h

    if creature is None:
        emit("Clic en una criatura para inspeccionarla", (160, 165, 175))
        return

    emit(f"Especie: {creature.species}  Facción: {creature.faction}")
    emit(f"Vida: {creature.health}/{creature.max_health}  Edad: {creature.age}/{creature.lifespan}")
    emit(f"Posición: ({creature.x}, {creature.y})  Visión: {creature.vision}")
    emit(_instruction_summary(creature))

    variables = getattr(getattr(creature, "execution", None), "variables", {}) or {}
    if variables:
        emit("Variables:", (180, 200, 230))
        for key in sorted(variables):
            value = variables[key]
            text = str(value)
            if len(text) > 26:
                text = text[:25] + "…"
            emit(f"  {key} = {text}")
    else:
        emit("Variables: (ninguna)", (160, 165, 175))
