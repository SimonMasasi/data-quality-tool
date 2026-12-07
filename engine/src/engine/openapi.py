"""Print the engine's OpenAPI schema (used by scripts/gen-types.sh)."""

import json

from pydantic import SecretStr

from engine.core.config import EngineSettings
from engine.main import create_app

if __name__ == "__main__":
    app = create_app(EngineSettings(token=SecretStr("schema-only")))
    print(json.dumps(app.openapi(), indent=2))
