from pydantic import BaseModel


class Quote(BaseModel):
    """A quotation and the person it is attributed to."""

    id: int
    text: str
    author: str
