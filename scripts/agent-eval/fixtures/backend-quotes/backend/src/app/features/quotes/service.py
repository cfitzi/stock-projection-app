from app.features.quotes.schemas import Quote

_QUOTES = (
    Quote(id=1, text="Simplicity is prerequisite for reliability.", author="Edsger W. Dijkstra"),
    Quote(id=2, text="Premature optimization is the root of all evil.", author="Donald Knuth"),
    Quote(id=3, text="Make it work, make it right, make it fast.", author="Kent Beck"),
)


def all_quotes() -> list[Quote]:
    """Return every built-in quote, in a stable order."""
    return list(_QUOTES)


def find_quote(quote_id: int) -> Quote | None:
    """Return the quote with ``quote_id``, or ``None`` when there is none."""
    return next((quote for quote in _QUOTES if quote.id == quote_id), None)
