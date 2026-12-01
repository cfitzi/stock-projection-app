import threading

import pytest

from app.core.concurrency import gather


def test_results_come_back_in_the_order_the_loads_were_given() -> None:
    assert gather(lambda: 1, lambda: "two", lambda: [3], lambda: None) == (1, "two", [3], None)


def test_the_loads_run_at_the_same_time() -> None:
    both = threading.Barrier(2, timeout=5)

    assert gather(both.wait, both.wait) in {(0, 1), (1, 0)}


def test_an_error_in_a_load_reaches_the_caller() -> None:
    def broken() -> int:
        raise ValueError("no data")

    with pytest.raises(ValueError, match="no data"):
        gather(lambda: 1, broken)
