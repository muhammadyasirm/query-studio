"""Lexical analysis: wraps the sqlglot tokenizer and adds position info,
UI categories and lexical error detection."""
import re
from typing import Optional

from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import TokenError
from sqlglot.tokens import Token as SqlglotToken

from app.core.config import STAGE_LEXICAL
from app.core.errors import PipelineError
from app.models.schemas import Token

_INVALID_CHARS = frozenset("\\")          # never valid outside a string/comment
_STRING_TYPES = {"STRING", "NATIONAL_STRING", "BIT_STRING", "HEX_STRING",
                 "BYTE_STRING", "RAW_STRING", "HEREDOC_STRING", "UNICODE_STRING"}
_IDENTIFIER_TYPES = {"IDENTIFIER", "VAR"}
_PUNCTUATION_TYPES = {"L_PAREN", "R_PAREN", "COMMA", "SEMICOLON", "DOT",
                      "L_BRACKET", "R_BRACKET", "L_BRACE", "R_BRACE", "COLON"}
_OPERATOR_TYPES = {"EQ", "NEQ", "LT", "LTE", "GT", "GTE", "PLUS", "DASH", "STAR",
                   "SLASH", "MOD", "DPIPE", "DCOLON", "ARROW", "DARROW", "AMP",
                   "PIPE", "CARET", "TILDA", "LR_ARROW", "NULLSAFE_EQ", "FARROW",
                   "HASH", "DIV", "LSHIFT", "RSHIFT"}
_FUNCTION_NAMES = frozenset({
    "COUNT", "SUM", "AVG", "MIN", "MAX", "COALESCE", "IFNULL", "NULLIF", "CONCAT",
    "UPPER", "LOWER", "LENGTH", "SUBSTRING", "SUBSTR", "TRIM", "ROUND", "ABS", "NOW",
    "DATE", "DATE_ADD", "DATE_SUB", "DATE_TRUNC", "DATE_FORMAT", "DATEDIFF", "EXTRACT",
    "CAST", "REPLACE", "ROW_NUMBER", "RANK", "DENSE_RANK", "CEIL", "FLOOR", "POWER",
    "GROUP_CONCAT", "STRING_AGG", "TO_CHAR", "CURDATE", "YEAR", "MONTH", "DAY",
})


def _line_col(sql: str, offset: int) -> tuple[int, int]:
    """1-based (line, column) of a character offset."""
    line = sql.count("\n", 0, offset) + 1
    return line, offset - sql.rfind("\n", 0, offset)


def _precheck(sql: str, dialect: str) -> None:
    """Detect unterminated strings/comments and invalid characters."""
    i, n = 0, len(sql)
    invalid = _INVALID_CHARS
    while i < n:
        c = sql[i]
        if sql.startswith("--", i) or (dialect == "mysql" and c == "#"):
            j = sql.find("\n", i)
            i = n if j == -1 else j
            continue
        if sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            if j == -1:
                line, col = _line_col(sql, i)
                raise PipelineError(STAGE_LEXICAL, "Unterminated block comment.", line, col,
                                    "Close the comment with */.")
            i = j + 2
            continue
        if c in invalid:
            line, col = _line_col(sql, i)
            raise PipelineError(STAGE_LEXICAL, f"Invalid character {c!r}.", line, col,
                                "Remove or replace this character; it is not valid SQL here.")
        if c in "'\"`":
            j = i + 1
            while True:
                if j >= n:
                    line, col = _line_col(sql, i)
                    what = "identifier" if c in "\"`" else "string literal"
                    raise PipelineError(STAGE_LEXICAL, f"Unterminated {what}.", line, col,
                                        f"Add a closing {c} to match the opening quote.")
                ch = sql[j]
                if ch == "\\" and dialect == "mysql" and c != "`":
                    j += 2
                    continue
                if ch == c:
                    if j + 1 < n and sql[j + 1] == c:
                        j += 2
                        continue
                    break
                j += 1
            i = j + 1
            continue
        i += 1


def _categorize(token: SqlglotToken, nxt: Optional[SqlglotToken], raw: str) -> str:
    name = token.token_type.name
    if name in _STRING_TYPES:
        return "LITERAL_STRING"
    if name == "NUMBER":
        return "LITERAL_NUMBER"
    is_call = nxt is not None and nxt.token_type.name == "L_PAREN"
    if is_call and (name == "VAR" or raw.upper() in _FUNCTION_NAMES):
        return "FUNCTION"
    if name in _IDENTIFIER_TYPES:
        return "IDENTIFIER"
    if name in _PUNCTUATION_TYPES:
        return "PUNCTUATION"
    if name in _OPERATOR_TYPES:
        return "OPERATOR"
    return "KEYWORD" if re.fullmatch(r"[A-Za-z_][A-Za-z_ ]*", raw) else "OPERATOR"


def tokenize(sql: str, dialect: str) -> list[Token]:
    """Tokenise ``sql`` for ``dialect`` ('mysql' | 'mongodb')."""
    if dialect == "mongodb":
        from app.core.mongodb import tokenize_mql
        return tokenize_mql(sql)
    _precheck(sql, dialect)
    try:
        raw_tokens = Dialect.get_or_raise(dialect).tokenize(sql)
    except TokenError as exc:
        match = re.search(r"(\d+):(\d+)", str(exc))
        line = int(match.group(1)) if match else None
        col = int(match.group(2)) if match else None
        raise PipelineError(STAGE_LEXICAL, f"Lexical error: {str(exc).splitlines()[0]}",
                            line, col, "Check quotes and special characters.") from exc
    except Exception as exc:  # defensive: tokenizer bugs must not crash the API
        raise PipelineError(STAGE_LEXICAL, f"Lexical error: {exc}") from exc

    tokens: list[Token] = []
    for index, raw in enumerate(raw_tokens):
        nxt = raw_tokens[index + 1] if index + 1 < len(raw_tokens) else None
        text = sql[raw.start: raw.end + 1] if raw.end >= raw.start else raw.text
        line, col = _line_col(sql, raw.start)
        tokens.append(Token(type=raw.token_type.name, value=text, line=line, column=col,
                            category=_categorize(raw, nxt, text)))  # type: ignore[arg-type]
    return tokens
