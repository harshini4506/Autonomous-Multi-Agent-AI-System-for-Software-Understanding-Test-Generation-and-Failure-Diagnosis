from fastapi import FastAPI, HTTPException
from typing import List, Dict, Any
from app.services.cart_service import CartItem, calculate_cart_total
from app.services.discount_service import calculate_discount

app = FastAPI(title="E-Commerce Core Service", version="1.0.0")

ITEMS_DB = [
    {"id": "item-1", "name": "Mechanical Keyboard", "price": 120.0, "stock": 15},
    {"id": "item-2", "name": "Wireless Gaming Mouse", "price": 60.0, "stock": 42},
    {"id": "item-3", "name": "Ultra-Wide Monitor", "price": 450.0, "stock": 8},
]

@app.get("/")
def read_root():
    return {"service": "E-Commerce Core Service", "status": "operational"}

@app.get("/items")
def list_items() -> List[Dict[str, Any]]:
    return ITEMS_DB

@app.post("/cart/checkout")
def checkout(items: List[CartItem], customer_tier: str = "REGULAR"):
    subtotal = calculate_cart_total(items)
    discount = calculate_discount(subtotal, customer_tier)
    final_amount = max(0.0, subtotal - discount)
    return {
        "subtotal": subtotal,
        "discount": discount,
        "final_amount": final_amount,
        "items_count": len(items)
    }
