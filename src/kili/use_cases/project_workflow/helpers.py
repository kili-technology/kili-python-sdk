"""Helpers shared by the project workflow use cases."""

from typing import Optional, TypeVar

T = TypeVar("T")


def required(value: Optional[T], name: str) -> T:
    """The value of an argument that only has a default so that the one before it can have one."""
    if value is None:
        raise ValueError(f"{name} is required")
    return value
