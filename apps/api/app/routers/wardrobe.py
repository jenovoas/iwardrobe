from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core import database
from app.models import user as user_models
from app.models import wardrobe as models
from app.routers.biometrics import get_current_user
from app.schemas import wardrobe as schemas

router = APIRouter()

OUTFIT_SLOTS = ("head", "top", "bottom", "feet", "accessories")

SLOT_CATEGORIES = {
    "head": {"Accesorios"},
    "top": {"Camisas", "Abrigos"},
    "bottom": {"Pantalones"},
    "feet": {"Zapatos"},
    "accessories": {"Accesorios"},
}


async def _get_owned_item(db: AsyncSession, item_id: int, user_id: int) -> models.WardrobeItem:
    result = await db.execute(
        select(models.WardrobeItem).where(
            models.WardrobeItem.id == item_id,
            models.WardrobeItem.user_id == user_id,
        )
    )
    item = result.scalars().first()
    if not item:
        # Do not reveal whether another user owns the item
        raise HTTPException(status_code=404, detail="Wardrobe item not found")
    return item


def _build_outfit_response(slots: Dict[str, Optional[models.WardrobeItem]]) -> schemas.OutfitOut:
    return schemas.OutfitOut(
        **{
            slot: schemas.WardrobeItemOut.model_validate(slots.get(slot)) if slots.get(slot) else None
            for slot in OUTFIT_SLOTS
        }
    )


async def _get_outfit_response(
    db: AsyncSession, outfit: Optional[models.UserOutfit], user_id: int
) -> schemas.OutfitOut:
    if outfit is None:
        return schemas.OutfitOut()

    slots = {slot: None for slot in OUTFIT_SLOTS}
    item_ids = [getattr(outfit, f"{slot}_id") for slot in OUTFIT_SLOTS]
    item_ids = [item_id for item_id in item_ids if item_id is not None]
    if not item_ids:
        return schemas.OutfitOut()

    result = await db.execute(
        select(models.WardrobeItem).where(
            models.WardrobeItem.id.in_(item_ids),
            models.WardrobeItem.user_id == user_id,
        )
    )
    items_by_id = {item.id: item for item in result.scalars().all()}
    for slot in OUTFIT_SLOTS:
        item_id = getattr(outfit, f"{slot}_id")
        if item_id is not None:
            slots[slot] = items_by_id.get(item_id)
    return _build_outfit_response(slots)


async def _get_or_create_wardrobe_state(db: AsyncSession, user_id: int) -> models.WardrobeState:
    result = await db.execute(
        select(models.WardrobeState).where(models.WardrobeState.user_id == user_id)
    )
    state = result.scalars().first()
    if state is None:
        state = models.WardrobeState(user_id=user_id, seeded=False)
        db.add(state)
    return state


@router.get("/wardrobe/items", response_model=list[schemas.WardrobeItemOut])
async def list_wardrobe_items(
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    result = await db.execute(
        select(models.WardrobeItem)
        .where(models.WardrobeItem.user_id == current_user.id)
        .order_by(models.WardrobeItem.id)
    )
    return result.scalars().all()


@router.post("/wardrobe/items", response_model=schemas.WardrobeItemOut)
async def create_wardrobe_item(
    item: schemas.WardrobeItemCreate,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    new_item = models.WardrobeItem(**item.model_dump(), user_id=current_user.id)
    db.add(new_item)
    await db.commit()
    await db.refresh(new_item)
    return new_item


@router.post("/wardrobe/seed", response_model=list[schemas.WardrobeItemOut])
async def seed_wardrobe(
    payload: schemas.WardrobeSeed,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    state = await _get_or_create_wardrobe_state(db, current_user.id)

    if not state.seeded:
        for item in payload.items:
            db.add(models.WardrobeItem(**item.model_dump(), user_id=current_user.id))
        state.seeded = True
        state.seeded_at = datetime.now(timezone.utc)
        await db.commit()

    result = await db.execute(
        select(models.WardrobeItem)
        .where(models.WardrobeItem.user_id == current_user.id)
        .order_by(models.WardrobeItem.id)
    )
    return result.scalars().all()


@router.get("/wardrobe/items/{item_id}", response_model=schemas.WardrobeItemOut)
async def read_wardrobe_item(
    item_id: int,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    return await _get_owned_item(db, item_id, current_user.id)


@router.put("/wardrobe/items/{item_id}", response_model=schemas.WardrobeItemOut)
@router.patch("/wardrobe/items/{item_id}", response_model=schemas.WardrobeItemOut)
async def update_wardrobe_item(
    item_id: int,
    payload: schemas.WardrobeItemUpdate,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    item = await _get_owned_item(db, item_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if key != "last_worn" and value is None:
            raise HTTPException(status_code=422, detail=f"Field '{key}' cannot be null")

    for key, value in updates.items():
        setattr(item, key, value)

    if "category" in updates:
        # Keep the user's outfit coherent if the category no longer matches its slot
        result = await db.execute(
            select(models.UserOutfit).where(models.UserOutfit.user_id == current_user.id)
        )
        outfit = result.scalars().first()
        if outfit is not None:
            for slot in OUTFIT_SLOTS:
                if getattr(outfit, f"{slot}_id") == item.id:
                    if item.category not in SLOT_CATEGORIES[slot]:
                        setattr(outfit, f"{slot}_id", None)

    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/wardrobe/items/{item_id}")
async def delete_wardrobe_item(
    item_id: int,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    item = await _get_owned_item(db, item_id, current_user.id)

    # Remove references from the user's outfit before deleting the item
    result = await db.execute(
        select(models.UserOutfit).where(models.UserOutfit.user_id == current_user.id)
    )
    outfit = result.scalars().first()
    if outfit is not None:
        for slot in OUTFIT_SLOTS:
            if getattr(outfit, f"{slot}_id") == item.id:
                setattr(outfit, f"{slot}_id", None)

    await db.delete(item)
    await db.commit()
    return {"detail": "Wardrobe item deleted"}


@router.get("/wardrobe/outfit", response_model=schemas.OutfitOut)
async def read_outfit(
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    result = await db.execute(
        select(models.UserOutfit).where(models.UserOutfit.user_id == current_user.id)
    )
    outfit = result.scalars().first()
    return await _get_outfit_response(db, outfit, current_user.id)


@router.put("/wardrobe/outfit", response_model=schemas.OutfitOut)
async def save_outfit(
    payload: schemas.OutfitSlots,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    resolved_slots: Dict[str, Optional[models.WardrobeItem]] = {}
    for slot in OUTFIT_SLOTS:
        item_id = getattr(payload, slot)
        if item_id is None:
            resolved_slots[slot] = None
            continue

        item = await _get_owned_item(db, item_id, current_user.id)
        if item.category not in SLOT_CATEGORIES[slot]:
            raise HTTPException(
                status_code=400,
                detail=f"Item category '{item.category}' is not valid for slot '{slot}'",
            )
        resolved_slots[slot] = item

    result = await db.execute(
        select(models.UserOutfit).where(models.UserOutfit.user_id == current_user.id)
    )
    outfit = result.scalars().first()
    if outfit is None:
        outfit = models.UserOutfit(user_id=current_user.id)
        db.add(outfit)

    for slot in OUTFIT_SLOTS:
        item = resolved_slots[slot]
        setattr(outfit, f"{slot}_id", item.id if item is not None else None)

    await db.commit()
    return _build_outfit_response(resolved_slots)
