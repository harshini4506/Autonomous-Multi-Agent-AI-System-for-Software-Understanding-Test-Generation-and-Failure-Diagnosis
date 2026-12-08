import pytest
from app.services.cart_service import CartItem, calculate_cart_total

def test_cart_total_basic():
    items = [
        CartItem(item_id="i-1", price=10.0, quantity=2),
        CartItem(item_id="i-2", price=20.0, quantity=1),
    ]
    assert calculate_cart_total(items) == 40.0
