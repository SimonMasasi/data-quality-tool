"""Schema → table → column discovery on source databases.

Queries each dialect's catalog directly (not SQLAlchemy's inspector) so names
come back exactly as stored (Oracle's upper-case names stay upper-case), and
one query returns row estimates for a whole schema.
"""

from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from engine.core.errors import NotFound, Unavailable
from engine.modules.metadata.dtos import ColumnInfo, SchemaList, TableDetail, TableInfo, TypeCategory
from engine.shared.dialects import Dialect

SCHEMAS_SQL = {
    Dialect.POSTGRESQL: (
        "SELECT schema_name AS name FROM information_schema.schemata"
        " WHERE schema_name NOT IN ('pg_catalog', 'information_schema')"
        " AND schema_name NOT LIKE 'pg\\_toast%' AND schema_name NOT LIKE 'pg\\_temp%' ORDER BY 1"
    ),
    Dialect.MYSQL: (
        "SELECT schema_name AS name FROM information_schema.schemata"
        " WHERE schema_name NOT IN ('mysql', 'sys', 'performance_schema', 'information_schema') ORDER BY 1"
    ),
    Dialect.ORACLE: "SELECT username AS \"name\" FROM all_users WHERE oracle_maintained = 'N' ORDER BY 1",
}

DEFAULT_SCHEMA_SQL = {
    Dialect.POSTGRESQL: "SELECT current_schema()",
    Dialect.MYSQL: "SELECT database()",
    Dialect.ORACLE: "SELECT sys_context('USERENV', 'CURRENT_SCHEMA') FROM dual",
}

TABLES_SQL = {
    Dialect.POSTGRESQL: """
        SELECT c.relname AS name,
               CASE WHEN c.relkind IN ('v', 'm') THEN 'view' ELSE 'table' END AS kind,
               CASE WHEN c.reltuples < 0 THEN NULL ELSE c.reltuples::bigint END AS estimated_rows,
               obj_description(c.oid, 'pg_class') AS comment
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = :schema AND c.relkind IN ('r', 'p', 'v', 'm')
        ORDER BY 1""",
    Dialect.MYSQL: """
        SELECT table_name AS name,
               CASE table_type WHEN 'VIEW' THEN 'view' ELSE 'table' END AS kind,
               table_rows AS estimated_rows,
               NULLIF(table_comment, '') AS comment
        FROM information_schema.tables WHERE table_schema = :schema ORDER BY 1""",
    Dialect.ORACLE: """
        SELECT t.table_name AS "name", 'table' AS "kind", t.num_rows AS "estimated_rows", tc.comments AS "comment"
        FROM all_tables t
        LEFT JOIN all_tab_comments tc ON tc.owner = t.owner AND tc.table_name = t.table_name
        WHERE t.owner = :schema AND t.dropped = 'NO' AND t.nested = 'NO' AND t.secondary = 'N'
        UNION ALL
        SELECT v.view_name, 'view', NULL, NULL FROM all_views v WHERE v.owner = :schema
        ORDER BY 1""",
}

COLUMNS_SQL = {
    Dialect.POSTGRESQL: """
        SELECT c.column_name AS name, c.ordinal_position AS position, c.data_type AS data_type,
               c.udt_name AS native_type, (c.is_nullable = 'YES') AS nullable,
               c.character_maximum_length AS max_length, c.numeric_precision AS precision,
               c.numeric_scale AS scale,
               col_description(format('%I.%I', c.table_schema, c.table_name)::regclass, c.ordinal_position) AS comment
        FROM information_schema.columns c
        WHERE c.table_schema = :schema AND c.table_name = :table
        ORDER BY c.ordinal_position""",
    Dialect.MYSQL: """
        SELECT column_name AS name, ordinal_position AS position, data_type AS data_type,
               column_type AS native_type, (is_nullable = 'YES') AS nullable,
               character_maximum_length AS max_length, numeric_precision AS `precision`,
               numeric_scale AS scale, NULLIF(column_comment, '') AS comment
        FROM information_schema.columns
        WHERE table_schema = :schema AND table_name = :table
        ORDER BY ordinal_position""",
    Dialect.ORACLE: """
        SELECT c.column_name AS "name", c.column_id AS "position", c.data_type AS "data_type",
               c.data_type AS "native_type", CASE c.nullable WHEN 'Y' THEN 1 ELSE 0 END AS "nullable",
               CASE WHEN c.char_length > 0 THEN c.char_length END AS "max_length",
               c.data_precision AS "precision", c.data_scale AS "scale", cc.comments AS "comment"
        FROM all_tab_columns c
        LEFT JOIN all_col_comments cc
          ON cc.owner = c.owner AND cc.table_name = c.table_name AND cc.column_name = c.column_name
        WHERE c.owner = :schema AND c.table_name = :table
        ORDER BY c.column_id""",
}

_STANDARD_PK_SQL = """
    SELECT kcu.column_name AS name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
      ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
     AND tc.table_name = kcu.table_name
    WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = :schema AND tc.table_name = :table
    ORDER BY kcu.ordinal_position"""

PRIMARY_KEY_SQL = {
    # pg_catalog, not information_schema: the latter hides constraints from
    # accounts that only have SELECT, which is exactly the account we recommend.
    Dialect.POSTGRESQL: """
        SELECT a.attname AS name
        FROM pg_index i
        JOIN pg_class c ON c.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
        WHERE i.indisprimary AND n.nspname = :schema AND c.relname = :table
        ORDER BY k.ord""",
    Dialect.MYSQL: _STANDARD_PK_SQL,
    Dialect.ORACLE: """
        SELECT cols.column_name AS "name"
        FROM all_constraints cons
        JOIN all_cons_columns cols ON cons.owner = cols.owner AND cons.constraint_name = cols.constraint_name
        WHERE cons.constraint_type = 'P' AND cons.owner = :schema AND cons.table_name = :table
        ORDER BY cols.position""",
}


def list_schemas(engine: Engine, dialect: Dialect) -> SchemaList:
    rows = _query(engine, SCHEMAS_SQL[dialect])
    default = _scalar(engine, DEFAULT_SCHEMA_SQL[dialect])
    return SchemaList(default_schema=default, schemas=[r["name"] for r in rows])


def list_tables(engine: Engine, dialect: Dialect, schema: str) -> list[TableInfo]:
    return [
        TableInfo(
            name=r["name"],
            kind=r["kind"],
            estimated_rows=int(r["estimated_rows"]) if r["estimated_rows"] is not None else None,
            comment=r["comment"],
        )
        for r in _query(engine, TABLES_SQL[dialect], schema=schema)
    ]


def describe_table(engine: Engine, dialect: Dialect, schema: str, table: str) -> TableDetail:
    rows = _query(engine, COLUMNS_SQL[dialect], schema=schema, table=table)
    if not rows:
        raise NotFound(f"Table {schema}.{table} not found or not visible to this account")
    pk = [r["name"] for r in _query(engine, PRIMARY_KEY_SQL[dialect], schema=schema, table=table)]
    columns = [
        ColumnInfo(
            name=r["name"],
            position=int(r["position"]),
            data_type=str(r["data_type"]),
            native_type=str(r["native_type"]),
            category=categorize(dialect, str(r["data_type"]), r["scale"]),
            nullable=bool(r["nullable"]),
            primary_key=r["name"] in pk,
            max_length=_int(r["max_length"]),
            precision=_int(r["precision"]),
            scale=_int(r["scale"]),
            comment=r["comment"],
        )
        for r in rows
    ]
    return TableDetail(schema_name=schema, name=table, columns=columns, primary_key=pk)


def categorize(dialect: Dialect, data_type: str, scale: Any) -> TypeCategory:
    t = data_type.lower()
    if dialect is Dialect.ORACLE and t == "number":
        return TypeCategory.INTEGER if scale == 0 else TypeCategory.DECIMAL
    if dialect is Dialect.ORACLE and t == "date":
        return TypeCategory.DATETIME  # Oracle DATE carries a time of day
    rules: list[tuple[tuple[str, ...], TypeCategory]] = [
        (("json",), TypeCategory.JSON),
        (("bool",), TypeCategory.BOOLEAN),
        (("timestamp", "datetime"), TypeCategory.DATETIME),
        (("interval",), TypeCategory.OTHER),
        (("date",), TypeCategory.DATE),
        (("time",), TypeCategory.TIME),
        (("char", "text", "clob", "string", "enum", "set", "uuid", "citext"), TypeCategory.STRING),
        (("blob", "bytea", "binary", "raw", "image"), TypeCategory.BINARY),
        (("int", "serial"), TypeCategory.INTEGER),
        (("numeric", "decimal", "number", "money"), TypeCategory.DECIMAL),
        (("float", "double", "real", "binary_double", "binary_float"), TypeCategory.FLOAT),
    ]
    for needles, category in rules:
        if any(n in t for n in needles):
            return category
    return TypeCategory.OTHER


def _int(value: Any) -> int | None:
    return int(value) if value is not None else None


def _query(engine: Engine, sql: str, **params: Any) -> list[dict[str, Any]]:
    try:
        with engine.connect() as conn:
            return [dict(r._mapping) for r in conn.execute(text(sql), params)]
    except DBAPIError as exc:
        raise Unavailable(f"Database error: {str(exc.orig).strip()}") from exc
    except SQLAlchemyError as exc:
        raise Unavailable(f"Database error: {exc}") from exc


def _scalar(engine: Engine, sql: str) -> Any:
    try:
        with engine.connect() as conn:
            return conn.scalar(text(sql))
    except SQLAlchemyError:
        return None
