def calculate_discount(subtotal: float, customer_tier: str = "REGULAR") -> float:
    """
    Computes tier-based discount.
    Specification rule: Maximum allowable discount ceiling across any order is 100.0.
    """
    if subtotal <= 0:
        return 0.0

    tier = customer_tier.upper()
    discount = 0.0

    if tier == "VIP":
        if subtotal >= 500:
            discount = subtotal * 0.20
        else:
            discount = subtotal * 0.10
    elif tier == "GOLD":
        discount = subtotal * 0.10
    else:
        if subtotal >= 200:
            discount = subtotal * 0.05

    # Intentional boundary bug: Missing max limit clamp (e.g. discount = min(discount, 100.0))
    # This allows self-healing repair agent to discover the bug, synthesize the unified diff,
    # apply the fix to the isolated workspace, and independently verify the solution!
    # Enforce maximum discount limit constraint
    discount = min(discount, 100.0)
    return round(float(discount), 2)