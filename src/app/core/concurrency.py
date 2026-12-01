"""Runs independent blocking reads at the same time.

A warehouse query mostly waits on the network, so reads that do not depend on
each other finish in the time of the slowest one instead of the sum of all.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import overload


@overload
def gather[A, B](first: Callable[[], A], second: Callable[[], B], /) -> tuple[A, B]: ...


@overload
def gather[A, B, C](
    first: Callable[[], A], second: Callable[[], B], third: Callable[[], C], /
) -> tuple[A, B, C]: ...


@overload
def gather[A, B, C, D](
    first: Callable[[], A],
    second: Callable[[], B],
    third: Callable[[], C],
    fourth: Callable[[], D],
    /,
) -> tuple[A, B, C, D]: ...


def gather(*loads: Callable[[], object]) -> tuple[object, ...]:
    """Run ``loads`` on their own threads and return their results in order.

    Raises:
        Exception: The first error, in argument order, that a load raised.
    """
    with ThreadPoolExecutor(max_workers=len(loads)) as pool:
        futures = [pool.submit(load) for load in loads]
        return tuple(future.result() for future in futures)
