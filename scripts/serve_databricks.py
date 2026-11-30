"""Start the app on Databricks Apps.

Databricks Apps run the one command in app.yaml behind their own proxy. The
platform gives the port in DATABRICKS_APP_PORT; app.yaml gives the host in
UVICORN_HOST. Paths are resolved from this file, not from the working
directory, because the platform does not document its working directory.

See docs/adr/0003-databricks-apps.md.
"""

import os
from pathlib import Path

import uvicorn

# In the deploy tree this file is scripts/serve_databricks.py, one level below
# app.yaml, the built frontend (static/) and the VERSION file.
APP_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    """Point the app at the files in the deploy tree, then serve."""
    os.environ.setdefault("APP_STATIC_DIR", str(APP_ROOT / "static"))
    version_file = APP_ROOT / "VERSION"
    if version_file.is_file():
        os.environ.setdefault("APP_VERSION", version_file.read_text().strip())
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=os.environ["UVICORN_HOST"],
        port=int(os.environ["DATABRICKS_APP_PORT"]),
    )


if __name__ == "__main__":
    main()
