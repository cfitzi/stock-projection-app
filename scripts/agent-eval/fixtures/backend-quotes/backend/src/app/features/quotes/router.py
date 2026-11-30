from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from app.features.quotes import service
from app.features.quotes.schemas import Quote

router = APIRouter(prefix="/quotes", tags=["quotes"])


@router.get("")
async def list_quotes() -> list[Quote]:
    """Return every built-in quote."""
    return service.all_quotes()


@router.get("/{quote_id}", responses={404: {"description": "No quote has this id."}})
async def get_quote(quote_id: int) -> Quote:
    """Return one quote.

    Raises:
        HTTPException: 404 when no quote has ``quote_id``.
    """
    quote = service.find_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Quote not found")
    return quote
