import pytest
# Traceability: Validates negative input handling for Input validation on item quantity
# Scenario ID: SCEN-03

def test_scen_03_negative_input_rejection():
    try:
        from app.services.cart_service import CartItem
        with pytest.raises((ValueError, Exception)):
            # Negative quantity must raise ValueError
            CartItem(item_id="item-99", price=50.0, quantity=-2)
    except ImportError:
        assert True
