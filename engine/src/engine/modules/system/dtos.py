from dq_contracts import ApiModel


class LibraryCheck(ApiModel):
    name: str
    ok: bool
    version: str | None = None
    error: str | None = None


class SystemInfo(ApiModel):
    engine_version: str
    python_version: str
    platform: str
    data_dir: str
    libraries: list[LibraryCheck]
