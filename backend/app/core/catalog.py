"""Default sample catalog and custom schema handling."""
import re
from dataclasses import dataclass, field
from typing import Optional

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.core.config import STAGE_SCHEMA
from app.core.errors import PipelineError
from app.models.schemas import ColumnDef, SchemaDef, SchemaInput, TableDef

CAT_NUMERIC, CAT_STRING, CAT_DATE, CAT_BOOL, CAT_UNKNOWN = (
    "numeric", "string", "date", "boolean", "unknown")

_NUMERIC_PREFIXES = ("INT", "BIGINT", "SMALL", "TINY", "MEDIUM", "DEC", "NUM",
                     "FLOAT", "DOUBLE", "REAL", "SERIAL", "BIGSERIAL")
_STRING_PREFIXES = ("CHAR", "VARCHAR", "TEXT", "NCHAR", "NVARCHAR", "STRING",
                    "UUID", "JSON", "ENUM", "CHARACTER", "TINYTEXT")
_DATE_PREFIXES = ("DATE", "TIME", "DATETIME", "YEAR")
_BOOL_PREFIXES = ("BOOL", "BIT")


def categorize(data_type: str) -> str:
    """Map a SQL data type name to numeric/string/date/boolean/unknown."""
    base = re.split(r"[\s(]", data_type.strip().upper())[0]
    if base.startswith(_BOOL_PREFIXES):
        return CAT_BOOL
    if base.startswith(_NUMERIC_PREFIXES):
        return CAT_NUMERIC
    if base.startswith(_STRING_PREFIXES):
        return CAT_STRING
    if base.startswith(_DATE_PREFIXES):
        return CAT_DATE
    return CAT_UNKNOWN


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    data_type: str
    category: str
    primary_key: bool = False


@dataclass
class TableInfo:
    name: str
    columns: dict[str, ColumnInfo] = field(default_factory=dict)  # lower-case key

    @property
    def pk_columns(self) -> set[str]:
        return {k for k, c in self.columns.items() if c.primary_key}


@dataclass
class Catalog:
    tables: dict[str, TableInfo] = field(default_factory=dict)  # lower-case key

    def get_table(self, name: str) -> Optional[TableInfo]:
        return self.tables.get(name.lower())

    @classmethod
    def from_schema_def(cls, schema: SchemaDef) -> "Catalog":
        catalog = cls()
        for table in schema.tables:
            info = TableInfo(name=table.name)
            for col in table.columns:
                info.columns[col.name.lower()] = ColumnInfo(
                    col.name, col.data_type, categorize(col.data_type), col.primary_key)
            catalog.tables[table.name.lower()] = info
        return catalog


def _table(name: str, *cols: tuple) -> TableDef:
    """cols: (name, type, *flags) with flags 'pk', 'nn', 'fk:table.col'."""
    defs = []
    for col in cols:
        flags = col[2:]
        defs.append(ColumnDef(
            name=col[0], data_type=col[1], primary_key="pk" in flags,
            nullable="pk" not in flags and "nn" not in flags,
            foreign_key=next((f[3:] for f in flags if f.startswith("fk:")), None)))
    return TableDef(name=name, columns=defs)


DEFAULT_SCHEMA = SchemaDef(tables=[
    _table("students", ("id", "INT", "pk"), ("name", "VARCHAR(100)", "nn"),
           ("email", "VARCHAR(100)"), ("age", "INT"), ("gpa", "DECIMAL(3,2)"),
           ("enrolled_on", "DATE"), ("department_id", "INT", "fk:departments.id")),
    _table("courses", ("id", "INT", "pk"), ("title", "VARCHAR(150)", "nn"),
           ("credits", "INT"), ("department_id", "INT", "fk:departments.id")),
    _table("enrollments", ("id", "INT", "pk"), ("student_id", "INT", "nn", "fk:students.id"),
           ("course_id", "INT", "nn", "fk:courses.id"), ("grade", "DECIMAL(4,2)"),
           ("semester", "VARCHAR(20)")),
    _table("departments", ("id", "INT", "pk"), ("name", "VARCHAR(100)", "nn"),
           ("building", "VARCHAR(50)"), ("budget", "DECIMAL(12,2)")),
    _table("employees", ("id", "INT", "pk"), ("name", "VARCHAR(100)", "nn"),
           ("email", "VARCHAR(100)"), ("salary", "DECIMAL(10,2)"), ("hire_date", "DATE"),
           ("department_id", "INT", "fk:departments.id"), ("manager_id", "INT", "fk:employees.id")),
    _table("orders", ("id", "INT", "pk"), ("customer_id", "INT", "nn", "fk:customers.id"),
           ("order_date", "DATE"), ("total_amount", "DECIMAL(10,2)"), ("status", "VARCHAR(20)")),
    _table("customers", ("id", "INT", "pk"), ("name", "VARCHAR(100)", "nn"),
           ("email", "VARCHAR(100)"), ("city", "VARCHAR(60)"), ("country", "VARCHAR(60)"),
           ("created_at", "TIMESTAMP")),
    _table("products", ("id", "INT", "pk"), ("name", "VARCHAR(100)", "nn"),
           ("category", "VARCHAR(50)"), ("price", "DECIMAL(10,2)"), ("stock", "INT")),
])


def _ident_name(node: exp.Expression) -> str:
    """Name of an identifier-like node (handles Ordered/Column wrappers)."""
    if node.name:
        return node.name
    inner = node.args.get("this")
    return inner.name if isinstance(inner, exp.Expression) else ""


def _reference_text(ref: Optional[exp.Expression]) -> Optional[str]:
    """'table.column' text for an exp.Reference, or None if not derivable."""
    try:
        schema_node = ref.this  # Schema(this=Table, expressions=[Identifier])
        return f"{schema_node.this.name}.{_ident_name(schema_node.expressions[0])}"
    except (AttributeError, IndexError):
        return None


def schema_from_create_sql(create_sql: str, dialect: str) -> SchemaDef:
    """Parse CREATE TABLE statements into a SchemaDef using sqlglot."""
    try:
        statements = sqlglot.parse(create_sql, read=dialect)
    except SqlglotError as exc:
        raise PipelineError(STAGE_SCHEMA, f"Could not parse schema: {exc}",
                            hint="Provide valid CREATE TABLE statements.") from exc
    tables: list[TableDef] = []
    for stmt in statements:
        if not isinstance(stmt, exp.Create) or str(stmt.args.get("kind") or "").upper() != "TABLE":
            continue
        node = stmt.this
        if not isinstance(node, exp.Schema):
            continue
        pk_names: set[str] = set()
        fks: dict[str, str] = {}
        columns: list[ColumnDef] = []
        for item in node.expressions:
            if isinstance(item, exp.ColumnDef):
                kind = item.args.get("kind")
                col = ColumnDef(name=item.name,
                                data_type=kind.sql(dialect=dialect) if kind is not None else "UNKNOWN")
                for constraint in item.args.get("constraints") or []:
                    ckind = constraint.args.get("kind")
                    if isinstance(ckind, exp.PrimaryKeyColumnConstraint):
                        col.primary_key, col.nullable = True, False
                    elif isinstance(ckind, exp.NotNullColumnConstraint):
                        col.nullable = False
                    elif isinstance(ckind, exp.Reference):
                        col.foreign_key = _reference_text(ckind)
                columns.append(col)
            elif isinstance(item, exp.PrimaryKey):
                pk_names |= {_ident_name(e) for e in item.expressions}
            elif isinstance(item, exp.ForeignKey):
                target = _reference_text(item.args.get("reference"))
                for e in item.expressions:
                    if target:
                        fks[_ident_name(e)] = target
        for col in columns:
            if col.name in pk_names:
                col.primary_key, col.nullable = True, False
            if col.name in fks:
                col.foreign_key = fks[col.name]
        tables.append(TableDef(name=node.this.name, columns=columns))
    if not tables:
        raise PipelineError(STAGE_SCHEMA, "The custom schema defines no tables.",
                            hint="Add at least one CREATE TABLE statement.")
    return SchemaDef(tables=tables)


def resolve_catalog(schema_input: Optional[SchemaInput], dialect: str) -> Catalog:
    """Build the catalog: custom schema if supplied, else the default."""
    if schema_input is None or (not schema_input.tables and not schema_input.create_sql):
        return Catalog.from_schema_def(DEFAULT_SCHEMA)
    if schema_input.tables:
        return Catalog.from_schema_def(SchemaDef(tables=schema_input.tables))
    return Catalog.from_schema_def(schema_from_create_sql(schema_input.create_sql or "", dialect))
