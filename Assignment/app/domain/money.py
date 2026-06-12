from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class Money:
    paisa: int

    def __post_init__(self) -> None:
        if self.paisa < 0:
            raise ValueError("Money cannot be negative")

    ZERO: ClassVar[Money]

    def add(self, other: Money) -> Money:
        return Money(self.paisa + other.paisa)

    def subtract(self, other: Money) -> Money:
        return Money(max(0, self.paisa - other.paisa))

    def multiply(self, quantity: int) -> Money:
        return Money(self.paisa * quantity)

    def fraction(self, numerator: int, denominator: int) -> Money:
        """Integer division — truncates toward zero (merchant-favorable rounding)."""
        return Money((self.paisa * numerator) // denominator)

    def cap(self, ceiling: Money) -> Money:
        return Money(min(self.paisa, ceiling.paisa))

    def to_display(self) -> str:
        rupees, p = divmod(self.paisa, 100)
        return f"₹{rupees}.{p:02d}"


Money.ZERO = Money(0)
