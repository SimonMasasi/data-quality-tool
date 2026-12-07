from enum import StrEnum

from dq_contracts.base import ApiModel


class ServiceName(StrEnum):
    ENGINE = "engine"
    SERVER = "server"


class HealthResponse(ApiModel):
    status: str = "ok"
    service: ServiceName
    version: str
    contracts_version: str
