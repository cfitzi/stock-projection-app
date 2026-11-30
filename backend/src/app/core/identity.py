from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

# Headers the Databricks Apps proxy adds for the signed-in user.
_HEADERS = {"email": "X-Forwarded-Email", "access": "X-Forwarded-Access-Token"}
_LOCAL_USER = "local-developer"


@dataclass(frozen=True, slots=True)
class Caller:
    """Who is asking, as the Databricks Apps proxy reports it.

    Attributes:
        email: The signed-in user's email, or a placeholder when the request
            did not come through the proxy (local development).
        token: The user's forwarded access token, used to query as the user so
            that row-level security applies. ``None`` outside Databricks.
    """

    email: str
    token: str | None

    @property
    def signed_in(self) -> bool:
        """Tell whether a user token reached the app."""
        return self.token is not None


def get_caller(request: Request) -> Caller:
    """Read the caller from the proxy headers of this request."""
    return Caller(
        email=request.headers.get(_HEADERS["email"]) or _LOCAL_USER,
        token=request.headers.get(_HEADERS["access"]) or None,
    )


CallerDep = Annotated[Caller, Depends(get_caller)]
