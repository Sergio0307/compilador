"""Fase 3: análisis semántico (validaciones de compilación, spec 2.8).

Recibe un SpeciesDef ya parseado y lo valida contra la spec. A diferencia
del lexer y el parser, que paran en el primer fallo, aquí recorremos todo
el AST y acumulamos TODOS los errores en una lista, para reportarlos juntos.
"""

from lang.errors import SemanticError
from lang.catalog import HEADER_KEYS, CONSTANTS, READONLY, ACTIONS, FUNCTIONS
from lang.ast_nodes import (
    Assign, Call, IfGoto, BinaryOp, UnaryOp, ChainedComparison,
)


class SemanticAnalyzer:
    def __init__(self, filename="<input>"):
        self.filename = filename
        self.errors = []

    def error(self, message, line=None, code=None):
        """Registra un error semántico y sigue analizando."""
        self.errors.append(
            SemanticError(message, line=line, filename=self.filename, code=code)
        )

    def analyze(self, species):
        """Valida `species` y devuelve la lista de errores (vacía si todo bien).

        Punto 2: cabecera. Los puntos 3 (goto a etiquetas existentes) y 4
        (asignación a percepción/constante) añaden aquí sus comprobaciones.
        """
        self.errors = []
        self._check_header(species)
        self._check_jumps(species)
        self._check_assignments(species)
        self._check_calls(species)
        return self.errors


    # Punto 2: cabecera (spec 2.2)


    @staticmethod
    def _is_number(value):
        """¿El valor crudo de cabecera era un literal numérico?
        El lexer separa números de nombres, así que un nombre nunca es
        todo dígitos (con '-' opcional delante)."""
        try:
            int(value)
            return True
        except ValueError:
            return False

    def _check_header(self, species):
        """Valida las cinco claves obligatorias, duplicadas, desconocidas,
        tipo (nombre/número) y rango. Acumula todos los fallos."""
        raw = species.header
        kinds = list(getattr(species, "header_kinds", []) or [])
        if len(kinds) != len(raw):
            kinds = ["number" if self._is_number(v) else "name" for _, v, _ in raw]

        seen = {}   # clave -> (valor, línea, tipo)
        for (key, value, line), kind in zip(raw, kinds):
            if key not in HEADER_KEYS:
                self.error(f"clave de cabecera desconocida '{key}'", line=line, code="E_SEM_003")
                continue
            if key in seen:
                self.error(f"clave de cabecera duplicada '{key}'", line=line, code="E_SEM_002")
                continue
            seen[key] = (value, line, kind)

        # Faltantes: rechazo (decisión A). Sin línea propia, se reportan
        # en la línea de 'creature' (primera línea de la cabecera).
        for key in HEADER_KEYS:
            if key not in seen:
                self.error(f"falta la clave obligatoria '{key}'", line=species.line, code="E_SEM_001")

        # Tipo y rango de cada clave presente
        for key, (value, line, kind) in seen.items():
            spec = HEADER_KEYS[key]
            if spec["kind"] == "name":
                if kind == "number" or self._is_number(value):
                    self.error(f"'{key}' debe ser un nombre, no un número", line=line, code="E_SEM_004")
                elif value == "":
                    self.error(f"'{key}' no puede estar vacío", line=line, code="E_SEM_004")
            else:   # "int"
                if kind != "number" or not self._is_number(value):
                    self.error(f"'{key}' debe ser un número entero", line=line, code="E_SEM_004")
                elif int(value) < spec["min"]:
                    self.error(
                        f"'{key}' debe ser >= {spec['min']} (se encontró {value})",
                        line=line,
                        code="E_SEM_005",
                    )


    # Punto 3: saltos a etiquetas existentes (spec 2.3 y 2.8)


    def _check_jumps(self, species):
        """Valida que cada goto / if...goto apunte a una etiqueta existente.

        Los nodos de salto (Goto, IfGoto) son los unicos con atributo
        `label`; Label usa `name`. Por eso basta un getattr, sin ramas por
        tipo de nodo.
        """
        labels = set(species.blocks)
        for block in species.blocks.values():
            for instr in block.instructions:
                destination = getattr(instr, "label", None)
                if destination is not None and destination not in labels:
                    self.error(
                        f"en el bloque '{block.label}': goto a etiqueta "
                        f"inexistente '{destination}'",
                        line=instr.line,
                        code="E_SEM_005",
                    )


    # Punto 4: no se puede asignar a una percepción ni a una constante (spec 2.3)


    def _check_assignments(self, species):
        """Rechaza asignaciones cuyo destino sea de solo lectura (READONLY).

        Solo acepta asignar a variables propias: crear una variable nueva
        (que no existía) está permitido; lo prohibido es pisar una
        percepción o una constante.
        """
        for block in species.blocks.values():
            for instr in block.instructions:
                if isinstance(instr, Assign) and instr.name in READONLY:
                    kind = "constante" if instr.name in CONSTANTS else "percepción"
                    self.error(
                        f"no se puede asignar a la {kind} '{instr.name}'",
                        line=instr.line,
                        code="E_SEM_006",
                    )


    # Acciones y funciones: nombre y aridad (spec 2.8)


    def _check_calls(self, species):
        """Valida las llamadas del catálogo.

        Un nodo Call aparece en dos sitios: como instrucción (una acción
        sola en su línea) o anidado en una expresión (una función). Se
        distinguen por su posición, no por su forma.
        """
        for block in species.blocks.values():
            for instr in block.instructions:
                if isinstance(instr, Call):
                    self._check_action(instr)
                    for arg in instr.args:
                        self._check_expr(arg)
                elif isinstance(instr, IfGoto):
                    self._check_expr(instr.condition)
                elif isinstance(instr, Assign):
                    self._check_expr(instr.expr)

    def _check_expr(self, node):
        """Recorre una expresión buscando llamadas a función."""
        if isinstance(node, Call):
            self._check_function(node)
            for arg in node.args:
                self._check_expr(arg)
        elif isinstance(node, BinaryOp):
            self._check_expr(node.left)
            self._check_expr(node.right)
        elif isinstance(node, ChainedComparison):
            for operand in node.operands:
                self._check_expr(operand)
        elif isinstance(node, UnaryOp):
            self._check_expr(node.operand)

    def _check_action(self, call):
        """Una acción debe existir en ACTIONS y traer su aridad exacta."""
        if call.name in ACTIONS:
            expected = ACTIONS[call.name]
            if len(call.args) != expected:
                self.error(
                    f"la acción '{call.name}' espera {expected} argumentos, "
                    f"se encontraron {len(call.args)}",
                    line=call.line,
                    code="E_SEM_007",
                )
        elif call.name in FUNCTIONS:
            self.error(
                f"'{call.name}' es una función: no se puede usar como instrucción",
                line=call.line,
                code="E_SEM_008",
            )
        else:
            self.error(f"acción desconocida '{call.name}'", line=call.line, code="E_SEM_009")

    def _check_function(self, call):
        """Una función debe existir en FUNCTIONS y traer su aridad exacta."""
        if call.name in FUNCTIONS:
            expected = FUNCTIONS[call.name]
            if len(call.args) != expected:
                self.error(
                    f"la función '{call.name}' espera {expected} argumentos, "
                    f"se encontraron {len(call.args)}",
                    line=call.line,
                    code="E_SEM_007",
                )
        elif call.name in ACTIONS:
            self.error(
                f"'{call.name}' es una acción: no se puede llamar dentro de "
                f"una expresión",
                line=call.line,
                code="E_SEM_008",
            )
        else:
            self.error(f"función desconocida '{call.name}'", line=call.line, code="E_SEM_009")