"""Store / inventory management routes (stock keeping units)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import STORE_ROLES, require_roles
from database import get_db
from models import InventoryItem, User

router = APIRouter(prefix="/inventory", tags=["inventory"])

_READ = require_roles("super_admin", "admin", "storekeeper", "pharmacist", "doctor", "nurse")
_WRITE = require_roles(*STORE_ROLES)


@router.get("/", response_model=List[schemas.InventoryItemOut])
def list_inventory(
    q: Optional[str] = Query(None, description="Search by name, SKU or category"),
    low_stock: Optional[bool] = Query(None, description="Only items at/below reorder level"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """List inventory items with optional search and low-stock filtering."""
    query = db.query(InventoryItem)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.filter(
            InventoryItem.name.ilike(like)
            | InventoryItem.sku.ilike(like)
            | InventoryItem.category.ilike(like)
        )
    if low_stock:
        query = query.filter(InventoryItem.quantity_in_stock <= InventoryItem.reorder_level)
    return query.order_by(InventoryItem.name).offset(skip).limit(limit).all()


@router.post("/", response_model=schemas.InventoryItemOut, status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    payload: schemas.InventoryItemCreate,
    db: Session = Depends(get_db),
    _: User = Depends(_WRITE),
):
    """Add a new stock item."""
    if db.query(InventoryItem).filter(InventoryItem.sku == payload.sku).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Inventory item with SKU {payload.sku!r} already exists",
        )

    item = InventoryItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{item_id}", response_model=schemas.InventoryItemOut)
def get_inventory_item(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Fetch a single stock item."""
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    return item


@router.put("/{item_id}", response_model=schemas.InventoryItemOut)
def update_inventory_item(
    item_id: int,
    payload: schemas.InventoryItemUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_WRITE),
):
    """Partially update a stock item (e.g. adjust quantity or reorder level)."""
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")

    updates = payload.model_dump(exclude_unset=True)
    if "sku" in updates and updates["sku"] != item.sku:
        if db.query(InventoryItem).filter(InventoryItem.sku == updates["sku"]).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Inventory item with SKU {updates['sku']!r} already exists",
            )

    for field, value in updates.items():
        setattr(item, field, value)

    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inventory_item(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_WRITE),
):
    """Remove a stock item."""
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    db.delete(item)
    db.commit()
    return None
