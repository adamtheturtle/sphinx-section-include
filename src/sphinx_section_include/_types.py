"""Narrow values read from Docutils' dynamically typed attributes."""

from typing import TypeGuard


def is_list(value: object, /) -> TypeGuard[list[object]]:
    """Identify a list with no assumptions about its elements."""
    return isinstance(value, list)


def is_string_list(value: object, /) -> TypeGuard[list[str]]:
    """Identify a Docutils ID or name list."""
    return is_list(value) and all(isinstance(item, str) for item in value)
