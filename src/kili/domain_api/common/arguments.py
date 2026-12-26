"""The arguments a method takes for one item, or for several."""

from collections.abc import Sequence
from typing import Optional, TypeVar, overload

T = TypeVar("T")


@overload
def one_or_several(
    one: Optional[T], several: Optional[list[T]], one_name: str, several_name: str
) -> Optional[list[T]]:
    ...


@overload
def one_or_several(
    one: Optional[T], several: Optional[Sequence[T]], one_name: str, several_name: str
) -> Optional[Sequence[T]]:
    ...


def one_or_several(
    one: Optional[T], several: Optional[Sequence[T]], one_name: str, several_name: str
) -> Optional[Sequence[T]]:
    """The items a pair of arguments gives: one with the first, several with the second.

    Returns:
        The items, or None when neither argument is given.

    Raises:
        ValueError: both arguments are given.
    """
    if one is None:
        return several
    if several is not None:
        raise ValueError(f"Give `{one_name}` or `{several_name}`: not both.")
    return [one]
