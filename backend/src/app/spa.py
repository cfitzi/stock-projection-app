from http import HTTPStatus
from pathlib import PurePosixPath

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

# Vite writes content-hashed files to assets/, so a changed file always has a
# new URL and the old one can be cached forever. Everything else (index.html
# above all) keeps its URL across deploys and must be revalidated.
_HASHED_ASSETS_PREFIX = "assets/"
_CACHE_FOREVER = "public, max-age=31536000, immutable"
_REVALIDATE = "no-cache"

_API_ROOT = "api"
_ENTRY_DOCUMENT = "index.html"


def _is_client_route(path: str) -> bool:
    """Tell a browser navigation apart from a request for a missing file.

    Client-side routes carry no file extension and never live under the API.
    Answering a missing ``.js`` or an unknown API path with ``index.html``
    would hide the 404 behind a 200 that the caller cannot parse. The cost:
    a client route whose last segment contains a dot (``/users/jane.doe``)
    is taken for a file, so the frontend must not define such routes.
    """
    requested = PurePosixPath(path)
    return requested.parts[:1] != (_API_ROOT,) and requested.suffix == ""


class SpaStaticFiles(StaticFiles):
    """Static file app for a single-page frontend.

    Existing files are served as they are. Paths that look like client-side
    routes get the entry document, so a deep link or a reload works.

    Mount it at ``/`` after every API route: it matches all paths, so a route
    registered later would never be reached. Construction raises
    ``RuntimeError`` if the directory does not exist.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Return the file at ``path``, or the entry document for a client route.

        Raises:
            HTTPException: 404 for a missing file or an unknown API path.
        """
        try:
            response = await super().get_response(path, scope)
        except HTTPException as err:
            if err.status_code != HTTPStatus.NOT_FOUND or not _is_client_route(path):
                raise
            path = _ENTRY_DOCUMENT
            response = await super().get_response(path, scope)
        is_hashed_asset = path.startswith(_HASHED_ASSETS_PREFIX)
        response.headers["Cache-Control"] = _CACHE_FOREVER if is_hashed_asset else _REVALIDATE
        return response
