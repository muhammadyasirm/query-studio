"""MongoDB Query Language (MQL) lexer, parser, semantic analyzer, and RA builder."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.catalog import CAT_BOOL, CAT_DATE, CAT_NUMERIC, CAT_STRING, Catalog, ColumnInfo
from app.core.config import MAX_AST_NODES, STAGE_LEXICAL, STAGE_RA, STAGE_SYNTAX
from app.core.errors import PipelineError
from app.core.relational_algebra import to_expression
from app.models.schemas import (
    AstNode,
    RaNode,
    RaResult,
    ResolvedColumn,
    SemanticCheck,
    SemanticResult,
    Token,
)

_STAGE_OPS = frozenset({
    "$match", "$project", "$group", "$sort", "$limit", "$skip",
    "$lookup", "$unwind", "$count", "$addFields",
})
_QUERY_OPS = frozenset({
    "$eq", "$ne", "$gt", "$gte", "$lt", "$lte", "$in", "$nin",
    "$and", "$or", "$nor", "$not", "$regex", "$options", "$exists",
    "$type", "$size", "$all", "$elemMatch", "$mod",
})
_ACCUM_OPS = frozenset({"$sum", "$avg", "$min", "$max", "$first", "$last", "$push", "$addToSet"})
_UPDATE_OPS = frozenset({"$set", "$unset", "$inc", "$push", "$pull", "$rename"})
_METHODS = frozenset({
    "find", "findOne", "aggregate", "countDocuments", "distinct",
    "sort", "limit", "skip", "project",
    "insertOne", "insertMany", "updateOne", "updateMany", "deleteOne", "deleteMany",
})
_READ_METHODS = frozenset({"find", "findOne", "aggregate", "countDocuments", "distinct"})
_KEYWORDS = frozenset({"db", "true", "false", "null"})

_CMP_SYMBOLS = {
    "$eq": "=", "$ne": "!=", "$gt": ">", "$gte": ">=",
    "$lt": "<", "$lte": "<=", "$in": "IN", "$nin": "NOT IN",
    "$regex": "~", "$exists": "EXISTS",
}


def _line_col(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    return line, offset - text.rfind("\n", 0, offset)


def tokenize_mql(query: str) -> list[Token]:
    """Tokenize a MongoDB shell query (MQL) with position info and UI categories."""
    tokens: list[Token] = []
    i, n = 0, len(query)
    while i < n:
        c = query[i]
        if c.isspace():
            i += 1
            continue
        if query.startswith("//", i):
            j = query.find("\n", i)
            i = n if j == -1 else j + 1
            continue
        if query.startswith("/*", i):
            j = query.find("*/", i + 2)
            if j == -1:
                line, col = _line_col(query, i)
                raise PipelineError(STAGE_LEXICAL, "Unterminated block comment.", line, col,
                                    "Close the comment with */.")
            i = j + 2
            continue
        line, col = _line_col(query, i)
        if c in ("'", '"'):
            j = i + 1
            while j < n:
                ch = query[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == c:
                    break
                j += 1
            if j >= n:
                raise PipelineError(STAGE_LEXICAL, "Unterminated string literal.", line, col,
                                    f"Add a closing {c} to match the opening quote.")
            val = query[i: j + 1]
            tokens.append(Token(type="STRING", value=val, line=line, column=col,
                                category="LITERAL_STRING"))
            i = j + 1
            continue
        if c in "{}[]():,.":
            tmap = {
                "{": "L_BRACE", "}": "R_BRACE", "[": "L_BRACKET", "]": "R_BRACKET",
                "(": "L_PAREN", ")": "R_PAREN", ":": "COLON", ",": "COMMA", ".": "DOT",
            }
            tokens.append(Token(type=tmap[c], value=c, line=line, column=col, category="PUNCTUATION"))
            i += 1
            continue
        if c == ";":
            tokens.append(Token(type="SEMICOLON", value=";", line=line, column=col,
                                category="PUNCTUATION"))
            i += 1
            continue
        if c == "*":
            tokens.append(Token(type="STAR", value="*", line=line, column=col, category="OPERATOR"))
            i += 1
            continue
        if c == "-" or c.isdigit():
            m = re.match(r"-?\d+(?:\.\d+)?", query[i:])
            if m:
                val = m.group(0)
                tokens.append(Token(type="NUMBER", value=val, line=line, column=col,
                                    category="LITERAL_NUMBER"))
                i += len(val)
                continue
        if c == "$":
            m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*", query[i:])
            if not m:
                raise PipelineError(STAGE_LEXICAL, f"Invalid '$' operator at position {col}.",
                                    line, col, "Expected a MongoDB operator such as $gt or $match.")
            val = m.group(0)
            if val in _STAGE_OPS:
                cat = "KEYWORD"
            elif val in _ACCUM_OPS:
                cat = "FUNCTION"
            else:
                cat = "OPERATOR"
            tokens.append(Token(type="MQL_OP", value=val, line=line, column=col, category=cat))  # type: ignore[arg-type]
            i += len(val)
            continue
        if c.isalpha() or c == "_":
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", query[i:])
            assert m is not None
            val = m.group(0)
            j = i + len(val)
            while j < n and query[j].isspace():
                j += 1
            is_call = j < n and query[j] == "("
            if val in _KEYWORDS:
                cat = "KEYWORD"
            elif is_call or val in _METHODS:
                cat = "FUNCTION"
            else:
                cat = "IDENTIFIER"
            tokens.append(Token(type="IDENT", value=val, line=line, column=col, category=cat))  # type: ignore[arg-type]
            i += len(val)
            continue
        raise PipelineError(
            STAGE_LEXICAL,
            f"Unexpected character {c!r} in MongoDB query.",
            line,
            col,
            "MongoDB queries use JS object syntax like db.collection.find({ field: value }).",
        )
    return tokens


@dataclass
class MqlValue:
    kind: str  # "object" | "array" | "string" | "number" | "bool" | "null"
    value: Any
    line: int
    column: int
    node_id: Optional[str] = None


@dataclass
class MqlCall:
    name: str
    args: list[MqlValue]
    line: int
    column: int


@dataclass
class ParsedMql:
    collection: str
    method: str
    args: list[MqlValue]
    chained: list[MqlCall]
    ast: AstNode
    node_count: int


class _MqlParser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self, offset: int = 0) -> Optional[Token]:
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else None

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def expect(self, *, value: Optional[str] = None, types: Optional[set[str]] = None,
               hint: str = "Check MongoDB shell syntax.") -> Token:
        tok = self.peek()
        if tok is None:
            last = self.tokens[-1] if self.tokens else None
            raise PipelineError(
                STAGE_SYNTAX,
                f"Unexpected end of query{f' (expected {value})' if value else ''}.",
                last.line if last else 1,
                last.column if last else 1,
                hint,
            )
        if value is not None and tok.value != value:
            raise PipelineError(
                STAGE_SYNTAX,
                f"Expected '{value}' but found '{tok.value}'.",
                tok.line,
                tok.column,
                hint,
            )
        if types is not None and tok.type not in types:
            raise PipelineError(
                STAGE_SYNTAX,
                f"Unexpected token '{tok.value}'.",
                tok.line,
                tok.column,
                hint,
            )
        return self.advance()

    @staticmethod
    def _unquote(raw: str) -> str:
        inner = raw[1:-1]
        return inner.replace('\\"', '"').replace("\\'", "'").replace("\\\\", "\\")

    def parse_query(self) -> tuple[str, str, list[MqlValue], list[MqlCall]]:
        if not self.tokens:
            raise PipelineError(STAGE_SYNTAX, "The query is empty.", 1, 1,
                                "Start with db.<collection>.find(...) or db.<collection>.aggregate([...]).")
        first = self.peek()
        assert first is not None
        if first.value.upper() in {"SELECT", "INSERT", "UPDATE", "DELETE", "WITH"}:
            raise PipelineError(
                STAGE_SYNTAX,
                f"SQL keyword '{first.value}' is not valid MongoDB syntax.",
                first.line,
                first.column,
                "Switch dialect to MySQL, or write a MongoDB query such as db.students.find({}).",
            )
        self.expect(value="db", hint="MongoDB queries start with db.<collection>.<method>(...).")
        self.expect(value=".", hint="Expected '.' after 'db', e.g. db.students.find({}).")
        col_tok = self.expect(types={"IDENT"}, hint="Expected collection name after 'db.'.")
        self.expect(value=".", hint=f"Expected '.' after collection '{col_tok.value}'.")
        method_tok = self.expect(types={"IDENT"}, hint="Expected method such as find() or aggregate().")
        if method_tok.value not in _METHODS:
            raise PipelineError(
                STAGE_SYNTAX,
                f"Unsupported MongoDB method '.{method_tok.value}()'.",
                method_tok.line,
                method_tok.column,
                "Supported methods: find, findOne, aggregate, countDocuments, distinct.",
            )
        args = self._parse_args()
        chained: list[MqlCall] = []
        while self.peek() is not None and self.peek().value == ".":  # type: ignore[union-attr]
            self.advance()
            ctok = self.expect(types={"IDENT"}, hint="Expected chained method name (sort, limit, skip).")
            cargs = self._parse_args()
            chained.append(MqlCall(name=ctok.value, args=cargs, line=ctok.line, column=ctok.column))
        if self.peek() is not None and self.peek().value == ";":  # type: ignore[union-attr]
            self.advance()
        if self.peek() is not None:
            extra = self.peek()
            assert extra is not None
            raise PipelineError(
                STAGE_SYNTAX,
                f"Unexpected trailing token '{extra.value}'.",
                extra.line,
                extra.column,
                "Remove extra tokens after the MongoDB query.",
            )
        return col_tok.value, method_tok.value, args, chained

    def _parse_args(self) -> list[MqlValue]:
        self.expect(value="(", hint="Expected '(' to open method arguments.")
        args: list[MqlValue] = []
        if self.peek() is not None and self.peek().value != ")":  # type: ignore[union-attr]
            while True:
                args.append(self._parse_value())
                nxt = self.peek()
                if nxt is not None and nxt.value == ",":
                    self.advance()
                    continue
                break
        self.expect(value=")", hint="Missing closing ')' for method arguments.")
        return args

    def _parse_value(self) -> MqlValue:
        tok = self.peek()
        if tok is None:
            last = self.tokens[-1]
            raise PipelineError(STAGE_SYNTAX, "Unexpected end of query while reading value.",
                                last.line, last.column, "Complete the expression.")
        if tok.value == "{":
            return self._parse_object()
        if tok.value == "[":
            return self._parse_array()
        if tok.type == "STRING":
            self.advance()
            return MqlValue("string", self._unquote(tok.value), tok.line, tok.column)
        if tok.type == "NUMBER":
            self.advance()
            num: Any = float(tok.value) if "." in tok.value else int(tok.value)
            return MqlValue("number", num, tok.line, tok.column)
        if tok.value in ("true", "false"):
            self.advance()
            return MqlValue("bool", tok.value == "true", tok.line, tok.column)
        if tok.value == "null":
            self.advance()
            return MqlValue("null", None, tok.line, tok.column)
        raise PipelineError(
            STAGE_SYNTAX,
            f"Unexpected token '{tok.value}' where a value was expected.",
            tok.line,
            tok.column,
            "Strings must be quoted ('...' or \"...\"), documents use {...}, arrays use [...].",
        )

    def _parse_object(self) -> MqlValue:
        open_tok = self.expect(value="{")
        pairs: list[tuple[str, MqlValue]] = []
        while self.peek() is not None and self.peek().value != "}":  # type: ignore[union-attr]
            ktok = self.peek()
            assert ktok is not None
            if ktok.type == "STRING":
                key = self._unquote(self.advance().value)
            elif ktok.type in ("IDENT", "MQL_OP"):
                key = self.advance().value
            else:
                raise PipelineError(
                    STAGE_SYNTAX,
                    f"Invalid object key '{ktok.value}'.",
                    ktok.line,
                    ktok.column,
                    "Document keys must be identifiers, $operators, or quoted strings.",
                )
            self.expect(value=":", hint=f"Expected ':' after key '{key}'.")
            val = self._parse_value()
            pairs.append((key, val))
            nxt = self.peek()
            if nxt is not None and nxt.value == ",":
                self.advance()
                if self.peek() is not None and self.peek().value == "}":  # type: ignore[union-attr]
                    break
            elif nxt is not None and nxt.value != "}":
                raise PipelineError(
                    STAGE_SYNTAX,
                    f"Expected ',' or '}}' after property '{key}', found '{nxt.value}'.",
                    nxt.line,
                    nxt.column,
                    "Separate document fields with commas.",
                )
        self.expect(value="}", hint="Missing closing '}' for document.")
        return MqlValue("object", pairs, open_tok.line, open_tok.column)

    def _parse_array(self) -> MqlValue:
        open_tok = self.expect(value="[")
        items: list[MqlValue] = []
        while self.peek() is not None and self.peek().value != "]":  # type: ignore[union-attr]
            items.append(self._parse_value())
            nxt = self.peek()
            if nxt is not None and nxt.value == ",":
                self.advance()
                if self.peek() is not None and self.peek().value == "]":  # type: ignore[union-attr]
                    break
            elif nxt is not None and nxt.value != "]":
                raise PipelineError(
                    STAGE_SYNTAX,
                    f"Expected ',' or ']' in array, found '{nxt.value}'.",
                    nxt.line,
                    nxt.column,
                    "Separate array elements with commas.",
                )
        self.expect(value="]", hint="Missing closing ']' for array.")
        return MqlValue("array", items, open_tok.line, open_tok.column)


def format_mql_val(v: MqlValue) -> str:
    if v.kind == "string":
        return f'"{v.value}"'
    if v.kind == "number":
        return str(v.value)
    if v.kind == "bool":
        return "true" if v.value else "false"
    if v.kind == "null":
        return "null"
    if v.kind == "array":
        return "[" + ", ".join(format_mql_val(x) for x in v.value) + "]"
    if v.kind == "object":
        return "{ " + ", ".join(f"{k}: {format_mql_val(val)}" for k, val in v.value) + " }"
    return str(v.value)


class _MqlAstBuilder:
    def __init__(self) -> None:
        self.counter = 0

    def _id(self, val: Optional[MqlValue] = None) -> str:
        self.counter += 1
        if self.counter > MAX_AST_NODES:
            raise PipelineError(STAGE_SYNTAX, f"Query is too large (over {MAX_AST_NODES} AST nodes).")
        nid = f"n{self.counter}"
        if val is not None:
            val.node_id = nid
        return nid

    def build_root(self, collection: str, method: str, args: list[MqlValue],
                   chained: list[MqlCall]) -> AstNode:
        root_id = self._id()
        col_node = AstNode(id=self._id(), node_type="Table", label="COLLECTION", value=collection)
        children: list[AstNode] = [col_node]

        if method in ("find", "findOne", "countDocuments"):
            if args:
                children.append(self._build_doc(args[0], "Where", "FILTER"))
            if len(args) > 1 and method in ("find", "findOne"):
                children.append(self._build_doc(args[1], "Projections", "PROJECTION"))
        elif method == "distinct":
            if args:
                children.append(AstNode(id=self._id(args[0]), node_type="Column",
                                        label="DISTINCT FIELD", value=str(args[0].value)))
            if len(args) > 1:
                children.append(self._build_doc(args[1], "Where", "FILTER"))
        elif method == "aggregate":
            if args and args[0].kind == "array":
                for idx, stage in enumerate(args[0].value, start=1):
                    children.append(self._build_stage(stage, idx))
            elif args:
                children.append(self._build_value_node(args[0], "Pipeline"))

        for call in chained:
            cname = call.name
            if cname == "sort" and call.args:
                children.append(self._build_doc(call.args[0], "Order", "SORT"))
            elif cname == "limit" and call.args:
                children.append(AstNode(id=self._id(call.args[0]), node_type="Limit",
                                        label="LIMIT", value=format_mql_val(call.args[0])))
            elif cname == "skip" and call.args:
                children.append(AstNode(id=self._id(call.args[0]), node_type="Offset",
                                        label="SKIP", value=format_mql_val(call.args[0])))
            elif cname == "project" and call.args:
                children.append(self._build_doc(call.args[0], "Projections", "PROJECTION"))
            else:
                children.append(AstNode(id=self._id(), node_type="Select",
                                        label=f".{cname}()",
                                        children=[self._build_value_node(a, "Arg") for a in call.args]))

        label_map = {
            "find": "FIND", "findOne": "FIND ONE", "aggregate": "AGGREGATE",
            "countDocuments": "COUNT", "distinct": "DISTINCT",
        }
        return AstNode(id=root_id, node_type="Select", label=label_map.get(method, method.upper()),
                       value=f"db.{collection}", children=children)

    def _build_stage(self, stage: MqlValue, idx: int) -> AstNode:
        if stage.kind != "object" or not stage.value:
            return self._build_value_node(stage, f"STAGE {idx}")
        key, body = stage.value[0]
        type_map = {
            "$match": ("Where", "$match"),
            "$project": ("Projections", "$project"),
            "$group": ("Group", "$group"),
            "$sort": ("Order", "$sort"),
            "$limit": ("Limit", "$limit"),
            "$skip": ("Offset", "$skip"),
            "$lookup": ("Join", "$lookup"),
            "$unwind": ("Distinct", "$unwind"),
            "$count": ("Select", "$count"),
            "$addFields": ("Projections", "$addFields"),
        }
        ntype, label = type_map.get(key, ("Select", key))
        if body.kind == "object":
            return self._build_doc(body, ntype, label, owner=stage)
        return AstNode(id=self._id(stage), node_type=ntype, label=label,
                       value=format_mql_val(body))

    def _build_doc(self, doc: MqlValue, node_type: str, label: str,
                   owner: Optional[MqlValue] = None) -> AstNode:
        nid = self._id(owner or doc)
        if owner is not None:
            doc.node_id = nid
        if doc.kind != "object":
            return AstNode(id=nid, node_type=node_type, label=label, value=format_mql_val(doc))
        kids = [self._build_kv(k, v) for k, v in doc.value]
        return AstNode(id=nid, node_type=node_type, label=label,
                       value="{}" if not kids else None, children=kids)

    def _build_kv(self, key: str, val: MqlValue) -> AstNode:
        is_op = key.startswith("$")
        if val.kind == "object":
            kids = [self._build_kv(k, v) for k, v in val.value]
            return AstNode(id=self._id(val), node_type="Select" if is_op else "Column",
                           label="Operator" if is_op else "Field", value=key, children=kids)
        if val.kind == "array":
            kids = [self._build_value_node(item, "Item") for item in val.value]
            return AstNode(id=self._id(val), node_type="Select" if is_op else "Column",
                           label="Logical" if is_op else "Field", value=key, children=kids)
        leaf = self._build_value_node(val, "Value")
        return AstNode(id=self._id(), node_type="Select" if is_op else "Column",
                       label=key if is_op else "Field", value=key, children=[leaf])

    def _build_value_node(self, val: MqlValue, label: str) -> AstNode:
        if val.kind == "object":
            return self._build_doc(val, "Subquery", label)
        if val.kind == "array":
            return AstNode(id=self._id(val), node_type="Projections", label="Array",
                           children=[self._build_value_node(x, "Item") for x in val.value])
        if val.kind == "bool":
            return AstNode(id=self._id(val), node_type="Boolean", label="Boolean",
                           value="true" if val.value else "false")
        if val.kind == "null":
            return AstNode(id=self._id(val), node_type="Null", label="Null", value="null")
        return AstNode(id=self._id(val), node_type="Literal",
                       label="String" if val.kind == "string" else "Number",
                       value=format_mql_val(val))


def parse_mql(query: str, *, allow_writes: bool = False) -> ParsedMql:
    """Parse a MongoDB shell query into a ParsedMql + JSON AstNode tree."""
    tokens = tokenize_mql(query)
    parser = _MqlParser(tokens)
    collection, method, args, chained = parser.parse_query()
    if not allow_writes and method not in _READ_METHODS:
        raise PipelineError(
            STAGE_SYNTAX,
            f"Only read/aggregation queries are supported in the compiler (found .{method}()).",
            hint="Use db.<collection>.find(...), findOne(...), aggregate([...]), countDocuments(...), or distinct(...).",
        )
    if method == "aggregate" and (not args or args[0].kind != "array"):
        raise PipelineError(STAGE_SYNTAX, "aggregate() requires an array of pipeline stages [...].",
                            hint="Example: db.students.aggregate([{ $match: { age: { $gt: 18 } } }])")
    if method == "distinct" and (not args or args[0].kind != "string"):
        raise PipelineError(STAGE_SYNTAX, "distinct() requires a field name string as its first argument.",
                            hint='Example: db.students.distinct("department_id", { age: { $gt: 18 } })')
    builder = _MqlAstBuilder()
    ast = builder.build_root(collection, method, args, chained)
    return ParsedMql(collection=collection, method=method, args=args,
                     chained=chained, ast=ast, node_count=builder.counter)


# ---------------- Semantic Analysis ----------------

def _lit_category(val: MqlValue) -> Optional[str]:
    if val.kind == "string":
        return CAT_STRING
    if val.kind == "number":
        return CAT_NUMERIC
    if val.kind == "bool":
        return CAT_BOOL
    return None


class _MqlSemanticAnalyzer:
    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self.checks: list[SemanticCheck] = []
        self.resolved: list[ResolvedColumn] = []
        self.seen_resolved: set[tuple[str, str]] = set()

    def add(self, status: str, message: str, node_id: Optional[str] = None) -> None:
        self.checks.append(SemanticCheck(status=status, message=message, node_id=node_id))  # type: ignore[arg-type]

    def resolve_field(self, field_name: str, col_name: str, fields: dict[str, ColumnInfo],
                      node_id: Optional[str], *, open_schema: bool = False,
                      allow_id: bool = True) -> Optional[ColumnInfo]:
        clean = field_name.lstrip("$")
        if clean == "_id" and allow_id:
            return ColumnInfo("_id", "ObjectId/INT", CAT_NUMERIC)
        base = clean.split(".", 1)[0].lower()
        info = fields.get(base)
        if info is None:
            if not open_schema:
                avail = ", ".join(c.name for c in fields.values())
                self.add("fail", f"Field '{clean}' does not exist in collection '{col_name}' (available: {avail})", node_id)
            return None
        key = (col_name, info.name)
        if key not in self.seen_resolved:
            self.seen_resolved.add(key)
            self.resolved.append(ResolvedColumn(column=f"{col_name}.{info.name}",
                                                table=col_name, data_type=info.data_type, node_id=node_id))
        self.add("pass", f"Field '{col_name}.{info.name}' resolved ({info.data_type})", node_id)
        return info

    def analyze(self, parsed: ParsedMql) -> SemanticResult:
        table = self.catalog.get_table(parsed.collection)
        open_schema = table is None
        fields: dict[str, ColumnInfo] = dict(table.columns) if table else {}
        if table is None:
            self.add("fail", f"Collection '{parsed.collection}' does not exist in the catalog",
                     parsed.ast.children[0].id if parsed.ast.children else None)
        else:
            self.add("pass", f"Collection '{table.name}' exists in the catalog",
                     parsed.ast.children[0].id if parsed.ast.children else None)

        col_label = table.name if table else parsed.collection
        if parsed.method in ("find", "findOne", "countDocuments"):
            if parsed.args:
                self._check_filter(parsed.args[0], col_label, fields, open_schema)
            if len(parsed.args) > 1 and parsed.method in ("find", "findOne"):
                self._check_projection(parsed.args[1], col_label, fields, open_schema)
        elif parsed.method == "distinct":
            if parsed.args and parsed.args[0].kind == "string":
                self.resolve_field(parsed.args[0].value, col_label, fields, parsed.args[0].node_id,
                                   open_schema=open_schema)
            if len(parsed.args) > 1:
                self._check_filter(parsed.args[1], col_label, fields, open_schema)
        elif parsed.method == "aggregate":
            self._check_pipeline(parsed.args[0], col_label, fields, open_schema)

        for call in parsed.chained:
            if call.name == "sort" and call.args:
                self._check_sort(call.args[0], col_label, fields, open_schema)
            elif call.name == "limit" and call.args:
                self._check_limit_val(call.args[0], "limit")
            elif call.name == "skip" and call.args:
                self._check_limit_val(call.args[0], "skip")
            elif call.name == "project" and call.args:
                self._check_projection(call.args[0], col_label, fields, open_schema)

        errors = [c for c in self.checks if c.status == "fail"]
        warnings = [c for c in self.checks if c.status == "warn"]
        return SemanticResult(valid=not errors, checks=self.checks, errors=errors,
                              warnings=warnings, resolved_columns=self.resolved)

    def _check_filter(self, doc: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                      open_schema: bool) -> None:
        if doc.kind != "object":
            self.add("fail", "Filter query must be a document {...}", doc.node_id)
            return
        for key, val in doc.value:
            if key in ("$and", "$or", "$nor"):
                if val.kind != "array" or not val.value:
                    self.add("fail", f"{key} requires a non-empty array of filter documents", val.node_id)
                else:
                    for item in val.value:
                        self._check_filter(item, col_name, fields, open_schema)
                continue
            if key == "$not":
                self._check_filter(val, col_name, fields, open_schema)
                continue
            if key.startswith("$"):
                if key not in _QUERY_OPS:
                    self.add("fail", f"Unknown MongoDB query operator '{key}'", val.node_id)
                continue
            info = self.resolve_field(key, col_name, fields, val.node_id, open_schema=open_schema)
            self._check_field_predicate(key, info, val)

    def _check_field_predicate(self, field_name: str, info: Optional[ColumnInfo], val: MqlValue) -> None:
        if val.kind == "object":
            for op, arg in val.value:
                if op not in _QUERY_OPS:
                    self.add("fail", f"Unknown comparison operator '{op}' on '{field_name}'", arg.node_id)
                    continue
                if op in ("$in", "$nin"):
                    if arg.kind != "array":
                        self.add("fail", f"{op} on '{field_name}' requires an array", arg.node_id)
                    elif info is not None:
                        for item in arg.value:
                            self._check_type_compat(field_name, info, item, op)
                elif op == "$regex":
                    if info is not None and info.category == CAT_NUMERIC:
                        self.add("warn", f"$regex applied to numeric field '{field_name}'", arg.node_id)
                elif op == "$exists":
                    if arg.kind != "bool":
                        self.add("fail", f"$exists on '{field_name}' expects a boolean", arg.node_id)
                elif info is not None:
                    self._check_type_compat(field_name, info, arg, op)
        elif info is not None:
            self._check_type_compat(field_name, info, val, "$eq")

    def _check_type_compat(self, field_name: str, info: ColumnInfo, val: MqlValue, op: str) -> None:
        vcat = _lit_category(val)
        if vcat is None or info.category == "unknown":
            return
        if vcat == info.category:
            self.add("pass", f"Predicate on '{field_name}' ({op}) has compatible type ({vcat})", val.node_id)
            return
        if info.category == CAT_DATE and vcat == CAT_STRING:
            self.add("pass", f"Date comparison on '{field_name}' uses ISO date string", val.node_id)
            return
        self.add("fail", f"Type mismatch on '{field_name}': expected {info.category}, got {vcat}",
                 val.node_id)

    def _check_projection(self, doc: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                          open_schema: bool) -> None:
        if doc.kind != "object":
            self.add("fail", "Projection must be a document {...}", doc.node_id)
            return
        modes: set[int] = set()
        for key, val in doc.value:
            if key.startswith("$"):
                self.add("fail", f"Invalid projection key '{key}'", val.node_id)
                continue
            self.resolve_field(key, col_name, fields, val.node_id, open_schema=open_schema)
            if val.kind == "number" and val.value in (0, 1):
                if key != "_id":
                    modes.add(int(val.value))
            elif val.kind == "string" and str(val.value).startswith("$"):
                self.resolve_field(str(val.value), col_name, fields, val.node_id, open_schema=open_schema)
        if len(modes) > 1:
            self.add("fail", "Cannot mix inclusion (1) and exclusion (0) in projection (except _id)",
                     doc.node_id)

    def _check_sort(self, doc: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                    open_schema: bool) -> None:
        if doc.kind != "object":
            self.add("fail", "Sort specification must be a document {...}", doc.node_id)
            return
        for key, val in doc.value:
            self.resolve_field(key, col_name, fields, val.node_id, open_schema=open_schema)
            if val.kind != "number" or val.value not in (1, -1):
                self.add("fail", f"Sort direction for '{key}' must be 1 (ASC) or -1 (DESC)", val.node_id)

    def _check_limit_val(self, val: MqlValue, label: str) -> None:
        if val.kind != "number" or not isinstance(val.value, int):
            self.add("fail", f"{label} must be an integer", val.node_id)
        elif val.value < 0:
            self.add("fail", f"{label} must not be negative", val.node_id)
        else:
            self.add("pass", f"{label} value ({val.value}) is valid", val.node_id)

    def _check_pipeline(self, arr: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                        open_schema: bool) -> None:
        cur_fields = dict(fields)
        for stage in arr.value:
            if stage.kind != "object" or len(stage.value) != 1:
                self.add("fail", "Each aggregation pipeline stage must be a single-key document", stage.node_id)
                continue
            op, body = stage.value[0]
            if op not in _STAGE_OPS:
                self.add("fail", f"Unsupported aggregation stage '{op}'", stage.node_id)
                continue
            self.add("pass", f"Pipeline stage {op} recognized", stage.node_id)
            if op == "$match":
                self._check_filter(body, col_name, cur_fields, open_schema)
            elif op == "$project":
                self._check_projection(body, col_name, cur_fields, open_schema)
            elif op == "$sort":
                self._check_sort(body, col_name, cur_fields, open_schema)
            elif op in ("$limit", "$skip"):
                self._check_limit_val(body, op)
            elif op == "$group":
                cur_fields = self._check_group(body, col_name, cur_fields, open_schema)
            elif op == "$lookup":
                self._check_lookup(body, col_name, cur_fields, open_schema)
            elif op == "$unwind":
                target = body.value if body.kind == "string" else ""
                if not target or not str(target).startswith("$"):
                    self.add("fail", "$unwind expects a field path like '$items'", body.node_id)

    def _check_group(self, body: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                     open_schema: bool) -> dict[str, ColumnInfo]:
        if body.kind != "object":
            self.add("fail", "$group requires a document", body.node_id)
            return fields
        new_fields: dict[str, ColumnInfo] = {}
        has_id = False
        for key, val in body.value:
            if key == "_id":
                has_id = True
                if val.kind == "string" and str(val.value).startswith("$"):
                    info = self.resolve_field(str(val.value), col_name, fields, val.node_id,
                                              open_schema=open_schema)
                    if info:
                        new_fields[info.name.lower()] = info
                continue
            if val.kind == "object" and val.value:
                acc_op, acc_arg = val.value[0]
                if acc_op not in _ACCUM_OPS:
                    self.add("fail", f"Unknown accumulator '{acc_op}' in $group", acc_arg.node_id)
                elif acc_arg.kind == "string" and str(acc_arg.value).startswith("$"):
                    info = self.resolve_field(str(acc_arg.value), col_name, fields, acc_arg.node_id,
                                              open_schema=open_schema)
                    if info and acc_op in ("$sum", "$avg") and info.category in (CAT_STRING, CAT_DATE):
                        self.add("fail", f"{acc_op} requires a numeric field, got {info.category}",
                                 acc_arg.node_id)
                new_fields[key.lower()] = ColumnInfo(key, "NUMBER", CAT_NUMERIC)
        if not has_id:
            self.add("fail", "$group stage must specify an _id expression", body.node_id)
        return new_fields or fields

    def _check_lookup(self, body: MqlValue, col_name: str, fields: dict[str, ColumnInfo],
                      open_schema: bool) -> None:
        if body.kind != "object":
            self.add("fail", "$lookup requires a document", body.node_id)
            return
        kv = dict(body.value)
        for req in ("from", "localField", "foreignField", "as"):
            if req not in kv:
                self.add("fail", f"$lookup is missing required field '{req}'", body.node_id)
                return
        target_name = str(kv["from"].value)
        target_table = self.catalog.get_table(target_name)
        if target_table is None:
            self.add("fail", f"$lookup target collection '{target_name}' does not exist in catalog",
                     kv["from"].node_id)
        else:
            self.add("pass", f"$lookup target collection '{target_table.name}' exists", kv["from"].node_id)
            self.resolve_field(str(kv["foreignField"].value), target_table.name,
                               target_table.columns, kv["foreignField"].node_id)
        self.resolve_field(str(kv["localField"].value), col_name, fields,
                           kv["localField"].node_id, open_schema=open_schema)
        alias = str(kv["as"].value)
        fields[alias.lower()] = ColumnInfo(alias, "ARRAY<DOCUMENT>", "unknown")


def analyze_mql(parsed: ParsedMql, catalog: Catalog) -> SemanticResult:
    """Run semantic checks on a parsed MongoDB query."""
    return _MqlSemanticAnalyzer(catalog).analyze(parsed)


# ---------------- Relational Algebra ----------------

def _filter_to_str(doc: MqlValue) -> str:
    if doc.kind != "object":
        return format_mql_val(doc)
    parts: list[str] = []
    for key, val in doc.value:
        if key in ("$and", "$or", "$nor") and val.kind == "array":
            joiner = " AND " if key == "$and" else (" OR " if key == "$or" else " NOR ")
            parts.append("(" + joiner.join(_filter_to_str(x) for x in val.value) + ")")
        elif val.kind == "object":
            for op, arg in val.value:
                sym = _CMP_SYMBOLS.get(op, op)
                parts.append(f"{key} {sym} {format_mql_val(arg)}")
        else:
            parts.append(f"{key} = {format_mql_val(val)}")
    return " AND ".join(parts) if parts else "true"


def build_mql_ra(parsed: ParsedMql) -> RaResult:
    """Convert a parsed MongoDB query into a relational algebra operator tree."""
    counter = 0

    def node(op: str, sym: str, args: list[str], children: Optional[list[RaNode]] = None) -> RaNode:
        nonlocal counter
        counter += 1
        return RaNode(id=f"ra{counter}", operator=op, symbol=sym, args=args, children=children or [])

    current = node("relation", "R", [parsed.collection])

    if parsed.method in ("find", "findOne", "countDocuments"):
        if parsed.args and parsed.args[0].kind == "object" and parsed.args[0].value:
            current = node("selection", "σ", [_filter_to_str(parsed.args[0])], [current])
        if parsed.method == "countDocuments":
            current = node("aggregation", "γ", ["COUNT(*)"], [current])
        elif len(parsed.args) > 1 and parsed.args[1].kind == "object" and parsed.args[1].value:
            cols = [k for k, v in parsed.args[1].value if v.value != 0]
            if cols:
                current = node("projection", "π", cols, [current])
        elif parsed.method == "find":
            current = node("projection", "π", ["*"], [current])
        if parsed.method == "findOne":
            current = node("limit", "λ", ["LIMIT 1"], [current])

    elif parsed.method == "distinct":
        if len(parsed.args) > 1 and parsed.args[1].kind == "object" and parsed.args[1].value:
            current = node("selection", "σ", [_filter_to_str(parsed.args[1])], [current])
        if parsed.args:
            current = node("projection", "π", [str(parsed.args[0].value)], [current])
        current = node("distinct", "δ", [], [current])

    elif parsed.method == "aggregate":
        for stage in parsed.args[0].value:
            if stage.kind != "object" or not stage.value:
                continue
            op, body = stage.value[0]
            if op == "$match":
                current = node("selection", "σ", [_filter_to_str(body)], [current])
            elif op == "$lookup" and body.kind == "object":
                kv = dict(body.value)
                rhs = node("relation", "R", [str(kv["from"].value)]) if "from" in kv else node("relation", "R", ["?"])
                cond = f"{kv['localField'].value} = {kv['foreignField'].value}" if "localField" in kv and "foreignField" in kv else ""
                current = node("join", "⟕", [cond] if cond else [], [current, rhs])
            elif op == "$group" and body.kind == "object":
                gargs: list[str] = []
                for k, v in body.value:
                    if k == "_id":
                        if v.kind != "null":
                            gargs.append(f"group by: {format_mql_val(v).strip('\"$')}")
                    elif v.kind == "object" and v.value:
                        aop, aarg = v.value[0]
                        gargs.append(f"{aop.lstrip('$').upper()}({format_mql_val(aarg).strip('\"')}) AS {k}")
                current = node("aggregation", "γ", gargs, [current])
            elif op == "$project" and body.kind == "object":
                cols = [k for k, v in body.value if v.value != 0]
                current = node("projection", "π", cols or ["*"], [current])
            elif op == "$sort" and body.kind == "object":
                sargs = [f"{k} {'ASC' if v.value == 1 else 'DESC'}" for k, v in body.value]
                current = node("sort", "τ", sargs, [current])
            elif op == "$limit":
                current = node("limit", "λ", [f"LIMIT {body.value}"], [current])
            elif op == "$skip":
                current = node("limit", "λ", [f"OFFSET {body.value}"], [current])
            elif op == "$count":
                current = node("aggregation", "γ", [f"COUNT(*) AS {body.value}"], [current])

    limit_args: list[str] = []
    for call in parsed.chained:
        if call.name == "sort" and call.args and call.args[0].kind == "object":
            sargs = [f"{k} {'ASC' if v.value == 1 else 'DESC'}" for k, v in call.args[0].value]
            current = node("sort", "τ", sargs, [current])
        elif call.name == "project" and call.args and call.args[0].kind == "object":
            cols = [k for k, v in call.args[0].value if v.value != 0]
            current = node("projection", "π", cols or ["*"], [current])
        elif call.name == "limit" and call.args:
            limit_args.append(f"LIMIT {call.args[0].value}")
        elif call.name == "skip" and call.args:
            limit_args.append(f"OFFSET {call.args[0].value}")
    if limit_args:
        current = node("limit", "λ", limit_args, [current])

    return RaResult(tree=current, expression=to_expression(current))
