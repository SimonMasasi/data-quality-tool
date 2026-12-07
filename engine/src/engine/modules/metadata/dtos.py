from enum import StrEnum

from dq_contracts import ApiModel


class TypeCategory(StrEnum):
    """Dialect-neutral column type, used to decide which profiling checks apply."""

    STRING = "string"
    INTEGER = "integer"
    DECIMAL = "decimal"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    TIME = "time"
    BINARY = "binary"
    JSON = "json"
    OTHER = "other"


class SchemaList(ApiModel):
    default_schema: str | None
    schemas: list[str]


class TableInfo(ApiModel):
    name: str
    kind: str  # table | view
    estimated_rows: int | None
    comment: str | None


class ColumnInfo(ApiModel):
    name: str
    position: int
    data_type: str
    native_type: str
    category: TypeCategory
    nullable: bool
    primary_key: bool
    max_length: int | None
    precision: int | None
    scale: int | None
    comment: str | None


class TableDetail(ApiModel):
    schema_name: str
    name: str
    columns: list[ColumnInfo]
    primary_key: list[str]
