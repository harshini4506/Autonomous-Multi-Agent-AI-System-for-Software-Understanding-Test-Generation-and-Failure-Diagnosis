from dataclasses import dataclass
from typing import List

@dataclass
class CartItem:
    item_id: str
    price: float
    quantity: int

    def __post_init__(self):
        if self.price < 0:
            raise ValueError(f"Price cannot be negative: {self.price}")
        if self.quantity <= 0:
            raise ValueError(f"Quantity must be positive integer: {self.quantity}")

def calculate_cart_total(items: List[CartItem]) -> float:
    """
    Calculates subtotal of all items in shopping cart.
    """
    total = sum(item.price * item.quantity for item in items)
    return round(float(total), 2)
