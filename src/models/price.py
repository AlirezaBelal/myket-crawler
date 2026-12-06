"""Shared validation and legacy projection for marketplace price observations."""
from typing import NamedTuple, Optional


MAX_PRICE = 2 ** 53 - 1
UNAVAILABLE_PRICE_KINDS = ("unknown", "unknown-unit", "invalid")


def validate_amount(amount):
    if type(amount) is not int or not 0 <= amount <= MAX_PRICE:
        raise ValueError("Price amount must be a nonnegative integer within the supported range")


class PriceObservation(NamedTuple):
    amount: Optional[int]
    currency: Optional[str]
    kind: str

    @property
    def legacy_toman(self) -> Optional[int]:
        if self.kind in UNAVAILABLE_PRICE_KINDS:
            if self.amount is not None or self.currency is not None:
                raise ValueError("Unavailable price cannot include an amount or currency")
            return None
        if self.kind != "exact":
            raise ValueError("Unsupported price quality")
        validate_amount(self.amount)
        if self.currency == "IRT":
            return self.amount
        if self.currency == "IRR":
            return self.amount // 10 if self.amount % 10 == 0 else None
        if self.currency == "free" and self.amount == 0:
            return 0
        raise ValueError("Exact price requires a recognized currency; a free price must be zero")
