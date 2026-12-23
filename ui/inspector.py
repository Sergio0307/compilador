"""Ficha de criatura seleccionada para la UI (estilo cuaderno de campo)."""

from ui.theme import (
    AMBER, BORDER, CORAL, MOSS, MUTED, PANEL, PARCHMENT, SAGE,
    draw_panel, draw_truncated,
)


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
        return f"pc={pc} · {name}"
    return f"pc={pc} (fin/envolverá a start)"


def draw_inspector(surface, rect, creature, font, title_font, mono_font=None):
    """Dibuja la ficha de `creature` o un estado vacío claro."""
    draw_panel(surface, rect, fill=PANEL, border=BORDER, radius=10)
    pad = max(8, int(rect.w * 0.035))
    title = title_font.render("Ficha de criatura", True, PARCHMENT)
    surface.blit(title, (rect.x + pad, rect.y + max(6, pad - 2)))
    y = rect.y + max(6, pad - 2) + title.get_height() + max(3, pad // 3)
    line_h = font.get_linesize()
    body = mono_font or font
    max_y = rect.bottom - max(6, pad // 2)
    max_w = rect.w - pad * 2

    def emit(text, color=PARCHMENT, use_body=False):
        nonlocal y
        f = body if use_body else font
        lh = f.get_linesize()
        if y + lh > max_y:
            return False
        shown = draw_truncated(surface, f, text, rect.x + pad, y, max_w, color)
        y += lh
        return True

    if creature is None:
        emit("Ninguna criatura seleccionada", SAGE)
        emit("Haz clic sobre una criatura para ver", MUTED)
        emit("su estado, variables y próxima acción.", MUTED)
        return

    # Cabecera de espécimen: nombre + facción
    emit(f"{creature.species}  ·  {creature.faction}", PARCHMENT)
    health_color = CORAL if creature.health <= max(1, creature.max_health * 0.3) else MOSS
    # Health actual sin presentarlo como máximo (no hay tope de vida)
    health_line = f"Vida {creature.health}    Edad {creature.age}/{creature.lifespan}"
    emit(health_line, health_color, use_body=True)
    emit(
        f"Posición ({creature.x}, {creature.y})    Visión {creature.vision}",
        SAGE, use_body=True,
    )
    emit(_instruction_summary(creature), AMBER, use_body=True)

    variables = getattr(getattr(creature, "execution", None), "variables", {}) or {}
    if variables:
        parts = [f"{k}={variables[k]}" for k in sorted(variables)]
        emit("Var: " + "  ".join(parts), PARCHMENT, use_body=True)
    else:
        emit("Variables: ninguna", MUTED)
