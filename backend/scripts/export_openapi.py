"""Write the API's OpenAPI schema to stdout.

The frontend client is generated from this output (scripts/generate-client.sh),
so the schema comes straight from the code and needs no running server.
"""

import json
import sys

from app.core.config import Settings
from app.main import create_app


def main() -> None:
    """Print the schema as stable, diff-friendly JSON."""
    # Explicit default settings: the schema must not depend on whatever
    # APP_* variables happen to be set in the caller's shell.
    schema = create_app(Settings.model_construct()).openapi()
    sys.stdout.write(json.dumps(schema, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
