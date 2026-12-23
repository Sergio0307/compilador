# lang/test_lexer.py
"""Tests del lexer con pytest."""

import pytest
from lang.lexer import Lexer
from lang.tokens import TokenType
from lang.errors import LexError


def test_lexer_basic():
    """Tokens básicos: número, identificador, símbolos."""
    src = "health 42\n"
    tokens = Lexer(src, "test.ins").tokenize()
    assert tokens[0].type == TokenType.IDENT
    assert tokens[0].value == "health"
    assert tokens[1].type == TokenType.NUMBER
    assert tokens[1].value == "42"
    assert tokens[2].type == TokenType.NEWLINE
    assert tokens[2].value == ""  # 1.3: NEWLINE vacío
    assert tokens[3].type == TokenType.EOF


def test_lexer_unicode_number_rejected():
    """1.1: dígitos Unicode (², ٣) deben lanzar LexError."""
    for bad in ["²", "٣", "¼"]:
        src = f"health {bad}\n"
        with pytest.raises(LexError) as exc:
            Lexer(src, "test.ins").tokenize()
        assert "inesperado" in str(exc.value).lower()


def test_lexer_bang_suggests_not_equal():
    """1.2: '!' solo sugiere '!='."""
    src = "!\n"
    with pytest.raises(LexError) as exc:
        Lexer(src, "test.ins").tokenize()
    assert "!=" in str(exc.value)


def test_lexer_bang_equals_is_neq():
    """'!=' produce token NEQ."""
    src = "!=\n"
    tokens = Lexer(src, "test.ins").tokenize()
    assert tokens[0].type == TokenType.NEQ
    assert tokens[0].value == "!="


def test_lexer_newline_empty_value():
    """1.3: NEWLINE tiene valor vacío."""
    src = "\n"
    tokens = Lexer(src, "test.ins").tokenize()
    assert tokens[0].type == TokenType.NEWLINE
    assert tokens[0].value == ""


def test_lexer_peek_negative_offset():
    """1.4: peek(offset<0) lanza ValueError."""
    lexer = Lexer("abc", "test.ins")
    with pytest.raises(ValueError):
        lexer.peek(-1)


def test_lexer_init_validates_source():
    """1.6: Lexer rechaza source no-str."""
    with pytest.raises(TypeError):
        Lexer(None, "test.ins")
    with pytest.raises(TypeError):
        Lexer(123, "test.ins")
    with pytest.raises(TypeError):
        Lexer(b"bytes", "test.ins")


def test_lexer_multiline_string_error():
    """String sin cerrar antes de \n lanza error con línea/columna."""
    src = '"hola\n'
    with pytest.raises(LexError) as exc:
        Lexer(src, "test.ins").tokenize()
    assert "sin cerrar" in str(exc.value).lower()
    assert exc.value.line == 1


def test_lexer_identifiers_are_ascii_and_bom_is_tolerated():
    """Identificadores ASCII; BOM inicial no rompe; letras Unicode no son ident."""
    tokens = Lexer("\ufeffcreature X\n", "test.ins").tokenize()
    assert tokens[0].type == TokenType.IDENT and tokens[0].value == "creature"
    with pytest.raises(LexError):
        Lexer("x\u00f1\n", "test.ins").tokenize()


def test_lexer_reserved_words():
    """if, goto, and, or, not son tokens dedicados."""
    src = "if goto and or not\n"
    tokens = Lexer(src, "test.ins").tokenize()
    assert tokens[0].type == TokenType.IF
    assert tokens[1].type == TokenType.GOTO
    assert tokens[2].type == TokenType.AND
    assert tokens[3].type == TokenType.OR
    assert tokens[4].type == TokenType.NOT


def test_lexer_two_char_symbols():
    """==, !=, <=, >= se reconocen como un token."""
    src = "== != <= >=\n"
    tokens = Lexer(src, "test.ins").tokenize()
    assert tokens[0].type == TokenType.EQ
    assert tokens[1].type == TokenType.NEQ
    assert tokens[2].type == TokenType.LE
    assert tokens[3].type == TokenType.GE


if __name__ == "__main__":
    pytest.main([__file__, "-v"])