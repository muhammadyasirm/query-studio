"""Bidirectional MySQL <-> MongoDB (MQL) conversion with change & warning tracking."""
from __future__ import annotations

import json
import re
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.core.config import MAX_QUERY_LENGTH, STAGE_TRANSPILE
from app.core.errors import PipelineError
from app.core.mongodb import MqlValue, format_mql_val, parse_mql
from app.core.sqlutil import get_arg
from app.models.schemas import TranspileResponse

_DIALECT_NAMES = {"mysql": "MySQL", "mongodb": "MongoDB"}


def _js_val(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, list):
        return "[" + ", ".join(_js_val(x) for x in v) + "]"
    if isinstance(v, dict):
        if not v:
            return "{}"
        return "{ " + ", ".join(f"{k}: {_js_val(val)}" for k, val in v.items()) + " }"
    return str(v)


def _lit_py(node: exp.Expression) -> Any:
    if isinstance(node, exp.Literal):
        if node.is_string:
            return node.this
        txt = str(node.this)
        return float(txt) if "." in txt else int(txt)
    if isinstance(node, exp.Neg) and isinstance(node.this, exp.Literal):
        v = _lit_py(node.this)
        return -v if isinstance(v, (int, float)) else v
    if isinstance(node, exp.Boolean):
        return bool(node.this)
    if isinstance(node, exp.Null):
        return None
    if isinstance(node, exp.Column):
        return f"${node.name}"
    return node.sql(dialect="mysql")


def _col_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Column):
        return node.name
    return node.sql(dialect="mysql").strip("`")


def _like_to_regex(pattern: str) -> str:
    escaped = re.escape(pattern)
    regex = escaped.replace(r"\%", ".*").replace(r"\_", ".")
    return f"^{regex}$"


def _sql_expr_to_mql_filter(node: exp.Expression, warnings: list[str]) -> dict[str, Any]:
    if isinstance(node, exp.Paren):
        return _sql_expr_to_mql_filter(node.this, warnings)
    if isinstance(node, exp.And):
        left = _sql_expr_to_mql_filter(node.this, warnings)
        right = _sql_expr_to_mql_filter(node.expression, warnings)
        if not (set(left) & set(right)) and "$and" not in left and "$and" not in right:
            return {**left, **right}
        return {"$and": [left, right]}
    if isinstance(node, exp.Or):
        return {"$or": [_sql_expr_to_mql_filter(node.this, warnings),
                        _sql_expr_to_mql_filter(node.expression, warnings)]}
    if isinstance(node, exp.Not):
        inner = _sql_expr_to_mql_filter(node.this, warnings)
        return {"$nor": [inner]}
    if isinstance(node, exp.EQ):
        return {_col_name(node.this): _lit_py(node.expression)}
    op_map = {
        exp.NEQ: "$ne", exp.GT: "$gt", exp.GTE: "$gte", exp.LT: "$lt", exp.LTE: "$lte",
    }
    for cls, mop in op_map.items():
        if isinstance(node, cls):
            return {_col_name(node.this): {mop: _lit_py(node.expression)}}
    if isinstance(node, exp.In):
        query = node.args.get("query")
        if query is not None:
            warnings.append("Subquery inside IN (...) cannot be expressed directly in a simple find() filter; review manually.")
            return {_col_name(node.this): {"$in": ["<subquery>"]}}
        vals = [_lit_py(e) for e in (node.expressions or [])]
        return {_col_name(node.this): {"$in": vals}}
    if isinstance(node, exp.Between):
        return {_col_name(node.this): {"$gte": _lit_py(node.args["low"]),
                                        "$lte": _lit_py(node.args["high"])}}
    if isinstance(node, (exp.Like, exp.ILike)):
        pat = str(_lit_py(node.expression))
        spec: dict[str, Any] = {"$regex": _like_to_regex(pat)}
        if isinstance(node, exp.ILike):
            spec["$options"] = "i"
        return {_col_name(node.this): spec}
    if isinstance(node, exp.Is):
        if isinstance(node.expression, exp.Null):
            return {_col_name(node.this): None}
    warnings.append(f"Condition '{node.sql(dialect='mysql')}' mapped approximately.")
    return {"$expr": node.sql(dialect="mysql")}


def _mysql_select_to_mongo(stmt: exp.Select, changes: list[str], warnings: list[str]) -> str:
    from_ = get_arg(stmt, "from", "from_")
    if from_ is None or not isinstance(from_.this, exp.Table):
        raise PipelineError(STAGE_TRANSPILE, "MySQL query must have a FROM <table> clause to convert to MongoDB.")
    collection = from_.this.name
    changes.append(f"Table `{collection}` mapped to MongoDB collection `db.{collection}`")

    joins = stmt.args.get("joins") or []
    where = stmt.args.get("where")
    group = stmt.args.get("group")
    having = stmt.args.get("having")
    order = stmt.args.get("order")
    limit = stmt.args.get("limit")
    offset = stmt.args.get("offset")
    projections = list(stmt.args.get("expressions") or [])
    is_distinct = bool(stmt.args.get("distinct"))
    has_aggs = any(isinstance(n, exp.AggFunc) for p in projections for n in p.walk())

    filt = _sql_expr_to_mql_filter(where.this, warnings) if where is not None else {}
    if where is not None:
        changes.append("WHERE clause translated to MongoDB filter document")

    # Simple COUNT(*) with no GROUP BY or JOIN
    if (
        len(projections) == 1
        and not joins
        and group is None
        and not having
        and isinstance(projections[0].unalias() if hasattr(projections[0], "unalias") else projections[0], exp.Count)
    ):
        cnt_expr = projections[0].this if isinstance(projections[0], exp.Alias) else projections[0]
        if isinstance(cnt_expr.this, exp.Star):
            changes.append("COUNT(*) translated to db.<collection>.countDocuments()")
            return f"db.{collection}.countDocuments({_js_val(filt)})"

    # Simple SELECT DISTINCT col FROM table
    if (
        is_distinct
        and len(projections) == 1
        and not joins
        and group is None
        and not has_aggs
        and order is None
        and limit is None
    ):
        col = _col_name(projections[0].this if isinstance(projections[0], exp.Alias) else projections[0])
        changes.append("SELECT DISTINCT translated to db.<collection>.distinct()")
        if filt:
            return f'db.{collection}.distinct("{col}", {_js_val(filt)})'
        return f'db.{collection}.distinct("{col}")'

    use_aggregate = bool(joins or group is not None or has_aggs or having is not None)
    if not use_aggregate:
        proj_doc: dict[str, Any] = {}
        is_star = len(projections) == 1 and isinstance(projections[0], exp.Star)
        if not is_star:
            for p in projections:
                if isinstance(p, exp.Star):
                    continue
                if isinstance(p, exp.Alias):
                    proj_doc[p.alias] = f"${_col_name(p.this)}" if isinstance(p.this, exp.Column) else 1
                else:
                    proj_doc[_col_name(p)] = 1
            if "_id" not in proj_doc:
                proj_doc["_id"] = 0
            changes.append("SELECT columns mapped to MongoDB projection document")

        call = f"db.{collection}.find({_js_val(filt)}"
        if proj_doc:
            call += f", {_js_val(proj_doc)}"
        call += ")"

        if order is not None:
            sort_doc = {
                _col_name(o.this if isinstance(o, exp.Ordered) else o): (-1 if isinstance(o, exp.Ordered) and o.args.get("desc") else 1)
                for o in order.expressions
            }
            call += f".sort({_js_val(sort_doc)})"
            changes.append("ORDER BY converted to .sort()")
        if offset is not None and offset.args.get("expression") is not None:
            call += f".skip({_lit_py(offset.args['expression'])})"
            changes.append("OFFSET converted to .skip()")
        if limit is not None and limit.args.get("expression") is not None:
            call += f".limit({_lit_py(limit.args['expression'])})"
            changes.append("LIMIT converted to .limit()")
        if is_distinct:
            warnings.append("Multi-column DISTINCT requires an aggregation $group pipeline; review output.")
        return call

    # Build aggregation pipeline
    stages: list[dict[str, Any]] = []
    if where is not None:
        stages.append({"$match": filt})

    for j in joins:
        if isinstance(j.this, exp.Table):
            jtable = j.this.name
            on = j.args.get("on")
            local_f, foreign_f = "id", "id"
            if isinstance(on, exp.EQ):
                local_f = _col_name(on.this)
                foreign_f = _col_name(on.expression)
            else:
                warnings.append(f"Complex JOIN ON condition on `{jtable}` simplified to equality lookup.")
            as_name = j.this.alias_or_name
            stages.append({
                "$lookup": {
                    "from": jtable,
                    "localField": local_f,
                    "foreignField": foreign_f,
                    "as": as_name,
                }
            })
            if j.side != "LEFT":
                stages.append({"$unwind": f"${as_name}"})
            changes.append(f"JOIN `{jtable}` converted to $lookup stage")

    if group is not None or has_aggs:
        group_doc: dict[str, Any] = {}
        if group is not None and group.expressions:
            if len(group.expressions) == 1:
                group_doc["_id"] = f"${_col_name(group.expressions[0])}"
            else:
                group_doc["_id"] = {
                    _col_name(g): f"${_col_name(g)}" for g in group.expressions
                }
        else:
            group_doc["_id"] = None
        for idx, p in enumerate(projections, start=1):
            alias = p.alias if isinstance(p, exp.Alias) else f"metric_{idx}"
            target = p.this if isinstance(p, exp.Alias) else p
            if isinstance(target, exp.Count):
                group_doc[alias] = {"$sum": 1}
            elif isinstance(target, exp.Sum):
                group_doc[alias] = {"$sum": f"${_col_name(target.this)}"}
            elif isinstance(target, exp.Avg):
                group_doc[alias] = {"$avg": f"${_col_name(target.this)}"}
            elif isinstance(target, exp.Min):
                group_doc[alias] = {"$min": f"${_col_name(target.this)}"}
            elif isinstance(target, exp.Max):
                group_doc[alias] = {"$max": f"${_col_name(target.this)}"}
        stages.append({"$group": group_doc})
        changes.append("GROUP BY / aggregates converted to $group pipeline stage")

    if having is not None:
        stages.append({"$match": _sql_expr_to_mql_filter(having.this, warnings)})
        changes.append("HAVING converted to post-$group $match stage")

    proj_stage: dict[str, Any] = {}
    for p in projections:
        if isinstance(p, exp.Star):
            continue
        if isinstance(p, exp.Alias) and not isinstance(p.this, exp.AggFunc):
            proj_stage[p.alias] = f"${_col_name(p.this)}" if isinstance(p.this, exp.Column) else 1
        elif isinstance(p, exp.Alias):
            proj_stage[p.alias] = 1
        elif isinstance(p, exp.Column):
            proj_stage[p.name] = 1
    if proj_stage and not (group is not None or has_aggs):
        stages.append({"$project": proj_stage})
        changes.append("SELECT list mapped to $project stage")

    if order is not None:
        sort_doc = {
            _col_name(o.this if isinstance(o, exp.Ordered) else o): (-1 if isinstance(o, exp.Ordered) and o.args.get("desc") else 1)
            for o in order.expressions
        }
        stages.append({"$sort": sort_doc})
        changes.append("ORDER BY converted to $sort stage")
    if offset is not None and offset.args.get("expression") is not None:
        stages.append({"$skip": _lit_py(offset.args["expression"])})
    if limit is not None and limit.args.get("expression") is not None:
        stages.append({"$limit": _lit_py(limit.args["expression"])})
        changes.append("LIMIT converted to $limit stage")

    lines = ",\n  ".join(_js_val(st) for st in stages)
    return f"db.{collection}.aggregate([\n  {lines}\n])"


def _mysql_to_mongodb(sql: str) -> TranspileResponse:
    changes: list[str] = []
    warnings: list[str] = []
    try:
        trees = [t for t in sqlglot.parse(sql, read="mysql") if t is not None]
    except SqlglotError as exc:
        raise PipelineError(STAGE_TRANSPILE, f"Could not parse MySQL query: {str(exc).splitlines()[0]}",
                            hint="Check that the query is valid MySQL syntax.") from exc
    if not trees:
        raise PipelineError(STAGE_TRANSPILE, "No SQL statements found to convert.")

    outputs: list[str] = []
    for stmt in trees:
        if isinstance(stmt, exp.Select):
            outputs.append(_mysql_select_to_mongo(stmt, changes, warnings))
        elif isinstance(stmt, exp.Insert):
            tbl = stmt.this.this.name if isinstance(stmt.this, exp.Schema) else stmt.this.name
            cols = [c.name for c in stmt.this.expressions] if isinstance(stmt.this, exp.Schema) else []
            vals_node = stmt.args.get("expression")
            docs: list[dict[str, Any]] = []
            if isinstance(vals_node, exp.Values):
                for tup in vals_node.expressions:
                    row_vals = [_lit_py(e) for e in tup.expressions]
                    doc = {cols[i] if i < len(cols) else f"col_{i+1}": v for i, v in enumerate(row_vals)}
                    docs.append(doc)
            if len(docs) <= 1:
                outputs.append(f"db.{tbl}.insertOne({_js_val(docs[0] if docs else {})})")
                changes.append("INSERT converted to db.<collection>.insertOne()")
            else:
                outputs.append(f"db.{tbl}.insertMany({_js_val(docs)})")
                changes.append("Multi-row INSERT converted to db.<collection>.insertMany()")
        elif isinstance(stmt, exp.Update):
            tbl = stmt.this.name
            set_doc = {_col_name(eq.this): _lit_py(eq.expression) for eq in (stmt.args.get("expressions") or []) if isinstance(eq, exp.EQ)}
            where = stmt.args.get("where")
            filt = _sql_expr_to_mql_filter(where.this, warnings) if where is not None else {}
            outputs.append(f"db.{tbl}.updateMany({_js_val(filt)}, {_js_val({'$set': set_doc})})")
            changes.append("UPDATE converted to db.<collection>.updateMany() with $set")
        elif isinstance(stmt, exp.Delete):
            tbl = stmt.this.name
            where = stmt.args.get("where")
            filt = _sql_expr_to_mql_filter(where.this, warnings) if where is not None else {}
            outputs.append(f"db.{tbl}.deleteMany({_js_val(filt)})")
            changes.append("DELETE converted to db.<collection>.deleteMany()")
        else:
            raise PipelineError(STAGE_TRANSPILE, f"MySQL statement '{type(stmt).__name__}' is not supported for MongoDB conversion.",
                                hint="Use SELECT, INSERT, UPDATE, or DELETE.")

    if not changes:
        changes.append("Converted MySQL statement to equivalent MongoDB MQL.")
    return TranspileResponse(original=sql.strip(), converted=";\n".join(outputs),
                             changes=list(dict.fromkeys(changes)), warnings=list(dict.fromkeys(warnings)))


# ---------------- MongoDB -> MySQL ----------------

def _mql_lit_sql(v: MqlValue) -> str:
    if v.kind == "string":
        escaped = str(v.value).replace("'", "''")
        return f"'{escaped}'"
    if v.kind == "number":
        return str(v.value)
    if v.kind == "bool":
        return "TRUE" if v.value else "FALSE"
    if v.kind == "null":
        return "NULL"
    return format_mql_val(v)


def _mql_filter_to_sql(doc: MqlValue, warnings: list[str]) -> str:
    if doc.kind != "object" or not doc.value:
        return ""
    clauses: list[str] = []
    op_sql = {"$eq": "=", "$ne": "!=", "$gt": ">", "$gte": ">=", "$lt": "<", "$lte": "<="}
    for key, val in doc.value:
        if key in ("$and", "$or", "$nor") and val.kind == "array":
            sub = [s for item in val.value if (s := _mql_filter_to_sql(item, warnings))]
            if not sub:
                continue
            if key == "$and":
                clauses.append("(" + " AND ".join(sub) + ")")
            elif key == "$or":
                clauses.append("(" + " OR ".join(sub) + ")")
            else:
                clauses.append("NOT (" + " OR ".join(sub) + ")")
            continue
        if key == "$not":
            sub = _mql_filter_to_sql(val, warnings)
            if sub:
                clauses.append(f"NOT ({sub})")
            continue
        col = f"`{key}`"
        if val.kind == "object":
            for op, arg in val.value:
                if op in op_sql:
                    if arg.kind == "null" and op == "$eq":
                        clauses.append(f"{col} IS NULL")
                    elif arg.kind == "null" and op == "$ne":
                        clauses.append(f"{col} IS NOT NULL")
                    else:
                        clauses.append(f"{col} {op_sql[op]} {_mql_lit_sql(arg)}")
                elif op in ("$in", "$nin") and arg.kind == "array":
                    items = ", ".join(_mql_lit_sql(x) for x in arg.value)
                    kw = "IN" if op == "$in" else "NOT IN"
                    clauses.append(f"{col} {kw} ({items})")
                elif op == "$regex":
                    pat = str(arg.value).lstrip("^").rstrip("$").replace(".*", "%").replace(".", "_")
                    clauses.append(f"{col} LIKE '{pat}'")
                elif op == "$exists":
                    clauses.append(f"{col} IS {'NOT NULL' if arg.value else 'NULL'}")
                else:
                    warnings.append(f"MongoDB operator '{op}' has no direct SQL equivalent; check predicate.")
                    clauses.append(f"{col} = {_mql_lit_sql(arg)}")
        elif val.kind == "null":
            clauses.append(f"{col} IS NULL")
        else:
            clauses.append(f"{col} = {_mql_lit_sql(val)}")
    return " AND ".join(clauses)


def _mongodb_to_mysql(query: str) -> TranspileResponse:
    parsed = parse_mql(query, allow_writes=True)
    changes: list[str] = [f"Collection `db.{parsed.collection}` mapped to MySQL table `{parsed.collection}`"]
    warnings: list[str] = []
    tbl = f"`{parsed.collection}`"

    if parsed.method in ("insertOne", "insertMany"):
        docs = parsed.args[0].value if parsed.method == "insertMany" and parsed.args else [parsed.args[0]]
        if not docs or docs[0].kind != "object":
            raise PipelineError(STAGE_TRANSPILE, "Expected document object inside insertOne/insertMany.")
        cols = [k for k, _ in docs[0].value]
        col_sql = ", ".join(f"`{c}`" for c in cols)
        rows = []
        for d in docs:
            kv = dict(d.value)
            rows.append("(" + ", ".join(_mql_lit_sql(kv[c]) if c in kv else "NULL" for c in cols) + ")")
        changes.append(f"{parsed.method}() converted to MySQL INSERT INTO")
        return TranspileResponse(
            original=query.strip(),
            converted=f"INSERT INTO {tbl} ({col_sql})\nVALUES {', '.join(rows)};",
            changes=changes,
            warnings=warnings,
        )

    if parsed.method in ("updateOne", "updateMany"):
        filt = _mql_filter_to_sql(parsed.args[0], warnings) if parsed.args else ""
        upd = parsed.args[1] if len(parsed.args) > 1 else None
        sets: list[str] = []
        if upd and upd.kind == "object":
            for op, body in upd.value:
                if op == "$set" and body.kind == "object":
                    sets.extend(f"`{k}` = {_mql_lit_sql(v)}" for k, v in body.value)
                elif op == "$inc" and body.kind == "object":
                    sets.extend(f"`{k}` = `{k}` + {_mql_lit_sql(v)}" for k, v in body.value)
                else:
                    warnings.append(f"Update operator '{op}' may require manual SQL adjustment.")
        sql_out = f"UPDATE {tbl}\nSET {', '.join(sets or ['col = NULL'])}"
        if filt:
            sql_out += f"\nWHERE {filt}"
        if parsed.method == "updateOne":
            sql_out += "\nLIMIT 1"
        changes.append(f"{parsed.method}() converted to MySQL UPDATE")
        return TranspileResponse(original=query.strip(), converted=sql_out + ";",
                                 changes=changes, warnings=warnings)

    if parsed.method in ("deleteOne", "deleteMany"):
        filt = _mql_filter_to_sql(parsed.args[0], warnings) if parsed.args else ""
        sql_out = f"DELETE FROM {tbl}"
        if filt:
            sql_out += f"\nWHERE {filt}"
        if parsed.method == "deleteOne":
            sql_out += "\nLIMIT 1"
        changes.append(f"{parsed.method}() converted to MySQL DELETE FROM")
        return TranspileResponse(original=query.strip(), converted=sql_out + ";",
                                 changes=changes, warnings=warnings)

    select_cols: list[str] = []
    joins: list[str] = []
    wheres: list[str] = []
    group_by: list[str] = []
    havings: list[str] = []
    order_by: list[str] = []
    limit_val: str | None = None
    skip_val: str | None = None
    distinct = False

    if parsed.method in ("find", "findOne", "countDocuments"):
        if parsed.args:
            w = _mql_filter_to_sql(parsed.args[0], warnings)
            if w:
                wheres.append(w)
                changes.append("MongoDB filter document converted to WHERE clause")
        if parsed.method == "countDocuments":
            select_cols = ["COUNT(*) AS total"]
            changes.append("countDocuments() converted to SELECT COUNT(*)")
        elif len(parsed.args) > 1 and parsed.args[1].kind == "object" and parsed.args[1].value:
            incl = [k for k, v in parsed.args[1].value if v.value != 0]
            excl = [k for k, v in parsed.args[1].value if v.value == 0]
            if incl:
                select_cols = [f"`{k}`" for k in incl]
            elif excl:
                warnings.append(f"Excluded fields ({', '.join(excl)}) omitted in SQL SELECT *; list explicit columns.")
            changes.append("MongoDB projection mapped to SELECT column list")
        if parsed.method == "findOne":
            limit_val = "1"
            changes.append("findOne() converted to LIMIT 1")
    elif parsed.method == "distinct":
        distinct = True
        if parsed.args:
            select_cols = [f"`{parsed.args[0].value}`"]
        if len(parsed.args) > 1:
            w = _mql_filter_to_sql(parsed.args[1], warnings)
            if w:
                wheres.append(w)
        changes.append("distinct() converted to SELECT DISTINCT")
    elif parsed.method == "aggregate":
        seen_group = False
        for st in parsed.args[0].value:
            if st.kind != "object" or not st.value:
                continue
            op, body = st.value[0]
            if op == "$match":
                w = _mql_filter_to_sql(body, warnings)
                if w:
                    (havings if seen_group else wheres).append(w)
                    changes.append("$match converted to HAVING" if seen_group else "$match converted to WHERE")
            elif op == "$lookup" and body.kind == "object":
                kv = dict(body.value)
                jtbl = str(kv["from"].value)
                lf = str(kv["localField"].value)
                ff = str(kv["foreignField"].value)
                alias = str(kv.get("as", kv["from"]).value)
                joins.append(f"LEFT JOIN `{jtbl}` AS `{alias}` ON {tbl}.`{lf}` = `{alias}`.`{ff}`")
                changes.append(f"$lookup `{jtbl}` converted to LEFT JOIN")
            elif op == "$group" and body.kind == "object":
                seen_group = True
                for k, v in body.value:
                    if k == "_id":
                        if v.kind == "string" and str(v.value).startswith("$"):
                            col = f"`{str(v.value).lstrip('$')}`"
                            group_by.append(col)
                            select_cols.append(col)
                        elif v.kind == "object":
                            for _, sub_v in v.value:
                                col = f"`{str(sub_v.value).lstrip('$')}`"
                                group_by.append(col)
                                select_cols.append(col)
                    elif v.kind == "object" and v.value:
                        aop, aarg = v.value[0]
                        fn = aop.lstrip("$").upper()
                        if fn == "SUM" and aarg.kind == "number" and aarg.value == 1:
                            select_cols.append(f"COUNT(*) AS `{k}`")
                        else:
                            arg_col = f"`{str(aarg.value).lstrip('$')}`"
                            select_cols.append(f"{fn}({arg_col}) AS `{k}`")
                changes.append("$group stage converted to GROUP BY and aggregate functions")
            elif op == "$project" and body.kind == "object":
                select_cols = []
                for k, v in body.value:
                    if v.kind == "number" and v.value == 0:
                        continue
                    if v.kind == "string" and str(v.value).startswith("$"):
                        src = str(v.value).lstrip("$")
                        select_cols.append(f"`{src}` AS `{k}`" if src != k else f"`{k}`")
                    else:
                        select_cols.append(f"`{k}`")
                changes.append("$project stage converted to SELECT column list")
            elif op == "$sort" and body.kind == "object":
                order_by = [f"`{k}` {'DESC' if v.value == -1 else 'ASC'}" for k, v in body.value]
                changes.append("$sort converted to ORDER BY")
            elif op == "$limit":
                limit_val = str(body.value)
                changes.append("$limit converted to LIMIT")
            elif op == "$skip":
                skip_val = str(body.value)
                changes.append("$skip converted to OFFSET")
            elif op == "$count":
                select_cols = [f"COUNT(*) AS `{body.value}`"]
                changes.append("$count converted to SELECT COUNT(*)")

    for call in parsed.chained:
        if call.name == "sort" and call.args and call.args[0].kind == "object":
            order_by = [f"`{k}` {'DESC' if v.value == -1 else 'ASC'}" for k, v in call.args[0].value]
            changes.append(".sort() converted to ORDER BY")
        elif call.name == "limit" and call.args:
            limit_val = str(call.args[0].value)
            changes.append(".limit() converted to LIMIT")
        elif call.name == "skip" and call.args:
            skip_val = str(call.args[0].value)
            changes.append(".skip() converted to OFFSET")

    proj_sql = ", ".join(select_cols) if select_cols else "*"
    distinct_kw = "DISTINCT " if distinct else ""
    parts = [f"SELECT {distinct_kw}{proj_sql}", f"FROM {tbl}"]
    parts.extend(joins)
    if wheres:
        parts.append(f"WHERE {' AND '.join(wheres)}")
    if group_by:
        parts.append(f"GROUP BY {', '.join(group_by)}")
    if havings:
        parts.append(f"HAVING {' AND '.join(havings)}")
    if order_by:
        parts.append(f"ORDER BY {', '.join(order_by)}")
    if limit_val is not None:
        parts.append(f"LIMIT {limit_val}")
    if skip_val is not None:
        parts.append(f"OFFSET {skip_val}")

    return TranspileResponse(
        original=query.strip(),
        converted="\n".join(parts) + ";",
        changes=list(dict.fromkeys(changes)),
        warnings=list(dict.fromkeys(warnings)),
    )


def transpile_sql(sql: str, source: str, target: str) -> TranspileResponse:
    """Convert ``sql`` between ``mysql`` and ``mongodb``."""
    if not sql or not sql.strip():
        raise PipelineError(STAGE_TRANSPILE, "The query is empty.",
                            hint="Type or paste a query to convert.")
    if len(sql) > MAX_QUERY_LENGTH:
        raise PipelineError(STAGE_TRANSPILE, f"Query exceeds {MAX_QUERY_LENGTH} characters.")
    if source == target:
        return TranspileResponse(
            original=sql.strip(),
            converted=sql.strip(),
            changes=[],
            warnings=["Source and target dialects are identical; no conversion applied."],
        )
    if source == "mysql" and target == "mongodb":
        return _mysql_to_mongodb(sql)
    if source == "mongodb" and target == "mysql":
        return _mongodb_to_mysql(sql)
    raise PipelineError(STAGE_TRANSPILE, f"Unsupported conversion: {_DIALECT_NAMES.get(source, source)} -> {_DIALECT_NAMES.get(target, target)}.")
