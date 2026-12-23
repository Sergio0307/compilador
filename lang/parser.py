# lang/parser.py — REEMPLAZAR COMPLETO

from lang.tokens import Token, TokenType
from lang.ast_nodes import (
    SpeciesDef, Block,
    Label, IfGoto, Goto, Call, Assign,
    Number, String, Identifier, BinaryOp, UnaryOp, ChainedComparison,
)
from lang.errors import ParseError

COMPARISON_TYPES = (
    TokenType.LT, TokenType.LE,
    TokenType.GT, TokenType.GE,
    TokenType.EQ, TokenType.NEQ,
)


class Parser:
    def __init__(self, tokens, filename="<input>"):
        self.tokens   = tokens
        self.pos      = 0
        self.filename = filename
        self._header_kinds = []
        self._creature_col = 0

        # Despacho de líneas del cuerpo: tipo de línea -> método que la parsea
        self._handlers = {
            "label":  self.parse_label,
            "assign": self.parse_assign,
            "action": self.parse_action,
            "goto":   self.parse_goto,
            "if":     self.parse_if_goto,
        }


    #manejo de la lista de tokens
    

    def peek(self, offset=0):
        """Mira el token actual (o el que está a `offset`), sin consumirlo."""
        i = self.pos + offset
        if i >= len(self.tokens):
            return self.tokens[-1]      # el último siempre es EOF
        return self.tokens[i]

    def advance(self):
        """Consume el token actual y lo devuelve."""
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def check(self, ttype):
        """¿El token actual es de este tipo? (no consume)"""
        return self.peek().type == ttype

    def match(self, ttype):
        """Si el token actual es de este tipo, lo consume y devuelve.
           Si no, devuelve None sin consumir nada."""
        if self.check(ttype):
            return self.advance()
        return None

    def expect(self, ttype):
        """Exige que el token actual sea de este tipo y lo consume.
           Si no lo es, lanza ParseError con línea y columna."""
        tok = self.peek()
        if tok.type != ttype:
            raise ParseError(
                f"se esperaba {ttype.name}, se encontró {tok.type.name} ({tok.value!r})",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_001",
            )
        return self.advance()


    # Utilidades de línea


    def skip_newlines(self):
        """Salta todos los NEWLINE seguidos (líneas en blanco)."""
        while self.match(TokenType.NEWLINE):
            pass

    def at_start_label(self):
        """¿Estamos en la etiqueta 'start:'? (IDENT 'start' + ':')"""
        return (self.peek().type == TokenType.IDENT
                and self.peek().value == "start"
                and self.peek(1).type == TokenType.COLON)


    # Cabecera (spec 2.2): líneas 'id valor' antes de 'start:'


    def parse_header_value(self):
        """Un valor de cabecera: nombre (IDENT o STRING) o número,
           con '-' opcional delante. Solo valida la FORMA: rangos,
           tipos y claves obligatorias son de la fase de semántica.
           Devuelve (valor_crudo, tipo), con tipo en {"number", "name", "string"}."""
        neg = self.match(TokenType.MINUS)
        tok = self.peek()
        if tok.type not in (TokenType.IDENT, TokenType.NUMBER, TokenType.STRING):
            raise ParseError(
                f"se esperaba un valor (nombre o número), se encontró "
                f"{tok.type.name} ({tok.value!r})",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_002",
            )
        self.advance()
        if neg and tok.type != TokenType.NUMBER:
            raise ParseError(
                f"después de '-' se esperaba un número, se encontró ({tok.value!r})",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_003",
            )
        if tok.type == TokenType.NUMBER:
            kind = "number"
        elif tok.type == TokenType.STRING:
            kind = "string"
        else:
            kind = "name"
        return ("-" if neg else "") + tok.value, kind

    def parse_header(self):
        """Cabecera: todo lo que aparece antes de la etiqueta 'start:'.
           Devuelve [(clave, valor, línea), ...] en orden de aparición.
           No valida las cinco claves obligatorias ni los rangos (fase 3).
           Deja el cursor apuntando a 'start:'."""
        entries = []
        self._header_kinds = []
        self._creature_col = 0
        while True:
            self.skip_newlines()

            # EOF sin haber visto 'start:' -> falta la etiqueta
            if self.check(TokenType.EOF):
                raise ParseError(
                    "falta la etiqueta 'start:'",
                    line=self.peek().line, col=self.peek().col,
                    filename=self.filename,
                    code="E_PAR_004",
                )

            # Fin de la cabecera: aparece 'start:'
            if self.at_start_label():
                if not entries:
                    raise ParseError(
                        "la primera línea no vacía debe ser 'creature <nombre>'",
                        line=self.peek().line, col=self.peek().col,
                        filename=self.filename,
                        code="E_PAR_005",
                    )
                break

            # Cada línea tiene la forma: id valor
            key = self.peek()
            if key.type != TokenType.IDENT:
                raise ParseError(
                    f"se esperaba una clave de cabecera (id valor), se encontró "
                    f"{key.type.name} ({key.value!r})",
                    line=key.line, col=key.col, filename=self.filename,
                    code="E_PAR_006",
                )

            # La primera línea no vacía debe ser 'creature <nombre>'
            if not entries and key.value != "creature":
                raise ParseError(
                    f"la primera línea de la cabecera debe ser 'creature <nombre>', "
                    f"se encontró ({key.value!r})",
                    line=key.line, col=key.col, filename=self.filename,
                    code="E_PAR_007",
                )

            if not entries and key.value == "creature":
                self._creature_col = key.col

            self.advance()
            value, kind = self.parse_header_value()
            entries.append((key.value, value, key.line))
            self._header_kinds.append(kind)

            # Tras el valor solo puede venir fin de línea
            fin = self.peek()
            if fin.type not in (TokenType.NEWLINE, TokenType.EOF):
                raise ParseError(
                    f"se esperaba fin de línea, se encontró "
                    f"{fin.type.name} ({fin.value!r})",
                    line=fin.line, col=fin.col, filename=self.filename,
                    code="E_PAR_008",
                )
            self.match(TokenType.NEWLINE)

        return entries


    def _header_value(self, entries, key):
        """Valor crudo de la primera entrada con esa clave, o '' si falta."""
        for k, v, _ in entries:
            if k == key:
                return v
        return ""

    def _header_int(self, entries, key):
        """Valor numérico de una clave de cabecera, o 0 si falta o no es un
           número escrito como tal. (Rangos y validez: fase de semántica.)"""
        try:
            return int(self._header_value(entries, key))
        except ValueError:
            return 0

    def parse_species(self):
        """Punto de entrada: parsea un archivo .ins completo.
           Cabecera ('id valor') + cuerpo agrupado en bloques por etiqueta.
           Devuelve un SpeciesDef:
             - nombre/facción y salud/visión/vida se rellenan best-effort
               ('' o 0 si faltan); la fase de semántica valida y aplica
               defaults. El campo `header` conserva lo crudo con su línea.
             - 'start:' ausente o primera línea ≠ 'creature': lo detecta
               parse_header. Etiqueta duplicada: ParseError aquí."""
        entries = self.parse_header()

        blocks = {}
        current_label = None
        current_instructions = []

        while not self.check(TokenType.EOF):
            self.skip_newlines()
            if self.check(TokenType.EOF):
                break
            node = self.parse_statement()

            if isinstance(node, Label):
                # Duplicada: ya cerrada (blocks) o la misma consecutiva
                if node.name in blocks or node.name == current_label:
                    raise ParseError(
                        f"etiqueta duplicada '{node.name}'",
                        line=node.line, col=node.col, filename=self.filename,
                        code="E_PAR_009",
                    )
                if current_label is not None:
                    blocks[current_label] = Block(current_label, current_instructions)
                current_label = node.name
                current_instructions = []
            elif current_label is None:
                # Defensivo: por construcción la primera etiqueta es 'start:'
                raise ParseError(
                    f"instrucción '{node.__class__.__name__}' antes de la "
                    f"primera etiqueta",
                    line=node.line, col=node.col, filename=self.filename,
                    code="E_PAR_010",
                )
            else:
                current_instructions.append(node)

        # El último bloque se cierra al terminar el archivo
        if current_label is not None:
            blocks[current_label] = Block(current_label, current_instructions)

        name = self._header_value(entries, "creature")
        line = next((ln for k, _, ln in entries if k == "creature"), 1)

        return SpeciesDef(
            name=name,
            faction=self._header_value(entries, "faction"),
            health=self._header_int(entries, "health"),
            vision=self._header_int(entries, "vision"),
            lifespan=self._header_int(entries, "lifespan"),
            blocks=blocks,
            header=entries,
            header_kinds=list(self._header_kinds),
            line=line,
            col=self._creature_col,
            filename=self.filename,
        )


    # Instrucciones del cuerpo (spec 2.3): una línea = una instrucción


    def _classify(self):
        """Tipo de la línea del cuerpo. Si no encaja en ninguna forma
           válida, lanza ParseError. Sin efectos secundarios: no avanza."""
        tok = self.peek()

        if tok.type == TokenType.GOTO:
            return "goto"
        if tok.type == TokenType.IF:
            return "if"
        if tok.type == TokenType.IDENT:
            # Las tres formas que empiezan con IDENT se resuelven con datos,
            # no con ramas: COLON -> etiqueta, ASSIGN -> asignación, LPAREN -> acción
            kind = {
                TokenType.COLON:  "label",
                TokenType.ASSIGN: "assign",
                TokenType.LPAREN: "action",
            }.get(self.peek(1).type)
            if kind:
                return kind
            nxt = self.peek(1)
            raise ParseError(
                f"línea no válida: se esperaba ':', '=' o '(' después de "
                f"{tok.value!r}, se encontró {nxt.type.name} ({nxt.value!r})",
                line=nxt.line, col=nxt.col, filename=self.filename,
                code="E_PAR_011",
            )
        raise ParseError(
            f"se esperaba una instrucción (etiqueta, goto, if, asignación "
            f"o acción), se encontró {tok.type.name} ({tok.value!r})",
            line=tok.line, col=tok.col, filename=self.filename,
            code="E_PAR_012",
        )

    def parse_statement(self):
        """Una línea del cuerpo. Consume la línea completa, incluido su
           NEWLINE. Devuelve Label, Goto, IfGoto, Assign o Call."""
        node = self._handlers[self._classify()]()

        # Tras la instrucción solo puede venir fin de línea
        fin = self.peek()
        if fin.type not in (TokenType.NEWLINE, TokenType.EOF):
            raise ParseError(
                f"se esperaba fin de línea, se encontró "
                f"{fin.type.name} ({fin.value!r})",
                line=fin.line, col=fin.col, filename=self.filename,
                code="E_PAR_013",
            )
        self.match(TokenType.NEWLINE)
        return node

    def parse_label(self):
        """name: -> Label. Marca un punto de salto; no consume turno."""
        name_tok = self.expect(TokenType.IDENT)
        self.expect(TokenType.COLON)
        return Label(name_tok.value, line=name_tok.line, col=name_tok.col)

    def parse_goto(self):
        """goto name -> Goto. (Que la etiqueta exista: fase 3.)"""
        gt = self.expect(TokenType.GOTO)
        name_tok = self._expect_label_name()
        return Goto(name_tok.value, line=gt.line, col=gt.col)

    def parse_if_goto(self):
        """if expr goto name -> IfGoto. La expresión se detiene sola en 'goto'
           porque es palabra reservada y ningún operador la incluye."""
        if_tok = self.expect(TokenType.IF)
        cond = self.parse_expression()
        if not self.check(TokenType.GOTO):
            tok = self.peek()
            raise ParseError(
                f"después de la expresión de 'if' se esperaba 'goto', "
                f"se encontró {tok.type.name} ({tok.value!r})",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_014",
            )
        self.advance()
        name_tok = self._expect_label_name()
        return IfGoto(cond, name_tok.value, line=if_tok.line, col=if_tok.col)

    def parse_action(self):
        """action(arg, ...) sola en su línea -> Call.
           (Que la acción exista y cuántos argumentos trae: fase 3.)"""
        name_tok = self.expect(TokenType.IDENT)
        self.expect(TokenType.LPAREN)
        return self.parse_call_args(name_tok)

    def _expect_label_name(self):
        """El nombre de una etiqueta después de 'goto'."""
        if not self.check(TokenType.IDENT):
            tok = self.peek()
            raise ParseError(
                f"se esperaba el nombre de una etiqueta, "
                f"se encontró {tok.type.name} ({tok.value!r})",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_015",
            )
        return self.advance()


    def parse_assign(self):
        """name = expr -> Assign. El '=' no puede ir dentro de una expresion
           ni encadenarse: x = y = 5 es error."""
        name_tok = self.expect(TokenType.IDENT)
        eq = self.expect(TokenType.ASSIGN)
        expr = self.parse_expression()
        if self.check(TokenType.ASSIGN):
            tok = self.peek()
            raise ParseError(
                "asignaciones encadenadas no permitidas (x = y = ...)",
                line=tok.line, col=tok.col, filename=self.filename,
                code="E_PAR_016",
            )
        return Assign(name_tok.value, expr, line=eq.line, col=eq.col)


    # Expresiones: nivel primario (atomos)


    def parse_primary(self):
        """Nivel mas basico: numeros, strings, identificadores, llamadas, parentesis."""
        tok = self.peek()

        # Numero
        if tok.type == TokenType.NUMBER:
            self.advance()
            return Number(int(tok.value), line=tok.line, col=tok.col)

        # String
        if tok.type == TokenType.STRING:
            self.advance()
            return String(tok.value, line=tok.line, col=tok.col)

        # Identificador: variable, percepcion o funcion (see, name, ...).
        # Un identificador seguido de '(' es una llamada: see(x, y), name(x, y)
        if tok.type == TokenType.IDENT:
            self.advance()
            if self.match(TokenType.LPAREN):
                return self.parse_call_args(tok)
            return Identifier(tok.value, line=tok.line, col=tok.col)

        # Parentesis: (expr)
        if tok.type == TokenType.LPAREN:
            self.advance()
            expr = self.parse_expression()
            self.expect(TokenType.RPAREN)
            return expr

        # Nada de lo anterior -> error
        raise ParseError(
            f"se esperaba una expresion, se encontro {tok.type.name} ({tok.value!r})",
            line=tok.line, col=tok.col, filename=self.filename,
            code="E_PAR_017",
        )

    def parse_call_args(self, name_tok):
        """Consume los argumentos y el ')' de una llamada ya abierta.
           Admite lista vacia: f()"""
        args = []
        if not self.check(TokenType.RPAREN):
            args.append(self.parse_expression())
            while self.match(TokenType.COMMA):
                args.append(self.parse_expression())
        self.expect(TokenType.RPAREN)
        return Call(name_tok.value, args, line=name_tok.line, col=name_tok.col)

    def parse_unary(self):
        """Operadores de prefijo: -x y not x, al mismo nivel de precedencia
           (spec 2.5). Llama a parse_unary para apilar: - - 5, not not x,
           - not x; not a < b se parsea como (not a) < b."""
        tok = self.peek()

        if tok.type == TokenType.MINUS:
            self.advance()
            return UnaryOp("-", self.parse_unary(), line=tok.line, col=tok.col)
        if tok.type == TokenType.NOT:
            self.advance()
            return UnaryOp("not", self.parse_unary(), line=tok.line, col=tok.col)

        return self.parse_primary()

    # Expresiones: cadena de precedencia (de menor a mayor)
    # or -> and -> comparaciones -> + - -> * / % -> unary (-, not) -> primary
    # Spec 2.5: paréntesis/llamadas, menos unario y not, * / %, + -, comparaciones,
    # and, or. El encadenado a < b < c usa ChainedComparison (cada operando una vez).

    def parse_or(self):
        left = self.parse_and()
        while self.check(TokenType.OR):
            op = self.advance()
            right = self.parse_and()
            left = BinaryOp("or", left, right, line=op.line, col=op.col)
        return left

    def parse_and(self):
        left = self.parse_comparison()
        while self.check(TokenType.AND):
            op = self.advance()
            right = self.parse_comparison()
            left = BinaryOp("and", left, right, line=op.line, col=op.col)
        return left

    def parse_not(self):
        """Compatibilidad: 'not' ya vive en el nivel unario (spec 2.5)."""
        return self.parse_comparison()

    def parse_comparison(self):
        """Comparaciones asociativas por la izquierda; encadenadas estilo Python:
           a < b < c  ->  ChainedComparison (evalúa cada operando una sola vez)."""
        first = self.parse_term()
        if self.peek().type not in COMPARISON_TYPES:
            return first
        operands = [first]
        operators = []
        while self.peek().type in COMPARISON_TYPES:
            op = self.advance()
            right = self.parse_term()
            operators.append((op.value, op.line, op.col))
            operands.append(right)
        if len(operators) == 1:
            symbol, line, col = operators[0]
            return BinaryOp(symbol, operands[0], operands[1], line=line, col=col)
        first_symbol, first_line, first_col = operators[0]
        return ChainedComparison(
            operands, operators, line=first_line, col=first_col
        )

    def parse_term(self):
        left = self.parse_factor()
        while self.peek().type in (TokenType.PLUS, TokenType.MINUS):
            op = self.advance()
            right = self.parse_factor()
            left = BinaryOp(op.value, left, right, line=op.line, col=op.col)
        return left

    def parse_factor(self):
        left = self.parse_unary()
        while self.peek().type in (TokenType.STAR, TokenType.SLASH, TokenType.PERCENT):
            op = self.advance()
            right = self.parse_unary()
            left = BinaryOp(op.value, left, right, line=op.line, col=op.col)
        return left

    def parse_expression(self):
        """Punto de entrada para cualquier expresion."""
        return self.parse_or()