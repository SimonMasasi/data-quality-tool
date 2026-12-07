from fastapi import APIRouter, Query

from engine.core.context import Ctx
from engine.modules.metadata import services
from engine.modules.metadata.dtos import SchemaList, TableDetail, TableInfo

# Schema and table names go in the query string: they may contain characters
# (e.g. `$` in Oracle) that are awkward in a path.
router = APIRouter(prefix="/connections/{connection_id}", tags=["metadata"])


@router.get("/schemas", response_model=SchemaList)
def schemas(connection_id: str, ctx: Ctx) -> SchemaList:
    engine, dialect = ctx.connections.engine(ctx.auth.require_session(), connection_id)
    return services.list_schemas(engine, dialect)


@router.get("/tables", response_model=list[TableInfo])
def tables(connection_id: str, ctx: Ctx, schema: str = Query(min_length=1)) -> list[TableInfo]:
    engine, dialect = ctx.connections.engine(ctx.auth.require_session(), connection_id)
    return services.list_tables(engine, dialect, schema)


@router.get("/table", response_model=TableDetail)
def table(
    connection_id: str, ctx: Ctx, schema: str = Query(min_length=1), name: str = Query(min_length=1)
) -> TableDetail:
    engine, dialect = ctx.connections.engine(ctx.auth.require_session(), connection_id)
    return services.describe_table(engine, dialect, schema, name)
