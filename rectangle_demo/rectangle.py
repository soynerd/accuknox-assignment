"""Custom Rectangle class fulfilling Topic 2 of the AccuKnox Django assignment."""

from collections.abc import Iterator


class Rectangle:
    """Iterable rectangle initialized with positive integer length and width.

    Note: The assignment PDF specifies iterating yields {'length': <VALUE>}
    followed by {width: <VALUE>} (missing quotes around 'width' in the PDF);
    this implementation yields valid Python dicts with string key 'width'.
    """

    def __init__(self, length: int, width: int) -> None:
        if isinstance(length, bool) or not isinstance(length, int):
            raise TypeError("length must be an integer.")
        if isinstance(width, bool) or not isinstance(width, int):
            raise TypeError("width must be an integer.")
        if length <= 0:
            raise ValueError("length must be a positive integer.")
        if width <= 0:
            raise ValueError("width must be a positive integer.")

        self.length = length
        self.width = width

    def __iter__(self) -> Iterator[dict[str, int]]:
        """Yield length first, then width, creating a fresh iterator each pass."""
        yield {"length": self.length}
        yield {"width": self.width}

    def __repr__(self) -> str:
        return f"Rectangle(length={self.length}, width={self.width})"
