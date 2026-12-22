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


async def _get_owned_outfit(db: AsyncSession, outfit_id: int, user_id: int) -> models.Outfit:
    result = await db.execute(
        select(models.Outfit).where(
            models.Outfit.id == outfit_id,
            models.Outfit.user_id == user_id,
        )
    )
    outfit = result.scalars().first()
    if not outfit:
        # Do not reveal whether another user owns the outfit
        raise HTTPException(status_code=404, detail="Outfit not found")
    return outfit


async def _get_wardrobe_state(db: AsyncSession, user_id: int) -> Optional[models.WardrobeState]:
    result = await db.execute(
        select(models.WardrobeState).where(models.WardrobeState.user_id == user_id)
    )
    return result.scalars().first()


async def _get_or_create_wardrobe_state(db: AsyncSession, user_id: int) -> models.WardrobeState:
    state = await _get_wardrobe_state(db, user_id)
    if state is None:
        state = models.WardrobeState(user_id=user_id, seeded=False)
        db.add(state)
    return state


def _outfit_slot_ids(outfit: models.Outfit) -> Dict[str, Optional[int]]:
    return {slot: getattr(outfit, f"{slot}_id") for slot in OUTFIT_SLOTS}


async def _load_items_by_id(db: AsyncSession, user_id: int, item_ids: set[int]) -> Dict[int, models.WardrobeItem]:
    if not item_ids:
        return {}
    result = await db.execute(
        select(models.WardrobeItem).where(
            models.WardrobeItem.id.in_(item_ids),
            models.WardrobeItem.user_id == user_id,
        )
    )
    return {item.id: item for item in result.scalars().all()}


def _outfit_slots_from_items(
    outfit: models.Outfit, items_by_id: Dict[int, models.WardrobeItem]
) -> Dict[str, Optional[models.WardrobeItem]]:
    slots = {}
    for slot in OUTFIT_SLOTS:
        item_id = getattr(outfit, f"{slot}_id")
        slots[slot] = items_by_id.get(item_id) if item_id is not None else None
    return slots


def _build_outfit_response(slots: Dict[str, Optional[models.WardrobeItem]]) -> schemas.OutfitOut:
    return schemas.OutfitOut(
        **{
            slot: schemas.WardrobeItemOut.model_validate(slots.get(slot)) if slots.get(slot) else None
            for slot in OUTFIT_SLOTS
        }
    )


def _build_outfit_detail(
    outfit: models.Outfit,
    slots: Dict[str, Optional[models.WardrobeItem]],
    is_active: bool,
) -> schemas.OutfitDetailOut:
    base = _build_outfit_response(slots)
    return schemas.OutfitDetailOut(
        id=outfit.id,
        user_id=outfit.user_id,
        name=outfit.name,
        is_active=is_active,
        created_at=outfit.created_at,
        updated_at=outfit.updated_at,
        **base.model_dump(),
    )


async def _outfit_slots(db: AsyncSession, outfit: models.Outfit) -> Dict[str, Optional[models.WardrobeItem]]:
    item_ids = {item_id for item_id in _outfit_slot_ids(outfit).values() if item_id is not None}
    items_by_id = await _load_items_by_id(db, outfit.user_id, item_ids)
    return _outfit_slots_from_items(outfit, items_by_id)


async def _outfit_detail_response(
    db: AsyncSession, outfit: models.Outfit, active_outfit_id: Optional[int]
) -> schemas.OutfitDetailOut:
    slots = await _outfit_slots(db, outfit)
    return _build_outfit_detail(outfit, slots, outfit.id == active_outfit_id)


async def _validate_slots(
    db: AsyncSession,
    user_id: int,
    requested_slots: Dict[str, Optional[int]],
) -> Dict[str, Optional[models.WardrobeItem]]:
    resolved: Dict[str, Optional[models.WardrobeItem]] = {}
    for slot in OUTFIT_SLOTS:
        item_id = requested_slots.get(slot)
        if item_id is None:
            resolved[slot] = None
            continue

        item = await _get_owned_item(db, item_id, user_id)
        if item.category not in SLOT_CATEGORIES[slot]:
            raise HTTPException(
                status_code=400,
                detail=f"Item category '{item.category}' is not valid for slot '{slot}'",
            )
        resolved[slot] = item
    return resolved


def _set_outfit_slots(
    outfit: models.Outfit, resolved_slots: Dict[str, Optional[models.WardrobeItem]]
) -> None:
    for slot in OUTFIT_SLOTS:
        item = resolved_slots[slot]
        setattr(outfit, f"{slot}_id", item.id if item is not None else None)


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
        # Keep every user's outfit coherent if the category no longer matches its slot
        result = await db.execute(
            select(models.Outfit).where(models.Outfit.user_id == current_user.id)
        )
        for outfit in result.scalars().all():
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

    # Remove references from all the user's outfits before deleting the item
    result = await db.execute(
        select(models.Outfit).where(models.Outfit.user_id == current_user.id)
    )
    for outfit in result.scalars().all():
        for slot in OUTFIT_SLOTS:
            if getattr(outfit, f"{slot}_id") == item.id:
                setattr(outfit, f"{slot}_id", None)

    await db.delete(item)
    await db.commit()
    return {"detail": "Wardrobe item deleted"}


@router.get("/wardrobe/outfits", response_model=list[schemas.OutfitDetailOut])
async def list_outfits(
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    state = await _get_wardrobe_state(db, current_user.id)
    active_outfit_id = state.active_outfit_id if state else None

    result = await db.execute(
        select(models.Outfit)
        .where(models.Outfit.user_id == current_user.id)
        .order_by(models.Outfit.id)
    )
    outfits = result.scalars().all()

    item_ids = {
        item_id
        for outfit in outfits
        for item_id in _outfit_slot_ids(outfit).values()
        if item_id is not None
    }
    items_by_id = await _load_items_by_id(db, current_user.id, item_ids)

    return [
        _build_outfit_detail(
            outfit,
            _outfit_slots_from_items(outfit, items_by_id),
            outfit.id == active_outfit_id,
        )
        for outfit in outfits
    ]


@router.post("/wardrobe/outfits", response_model=schemas.OutfitDetailOut)
async def create_outfit(
    payload: schemas.OutfitCreate,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    requested_slots = payload.model_dump(exclude={"name"})
    resolved_slots = await _validate_slots(db, current_user.id, requested_slots)

    outfit = models.Outfit(user_id=current_user.id, name=payload.name)
    _set_outfit_slots(outfit, resolved_slots)
    db.add(outfit)
    await db.flush()

    state = await _get_or_create_wardrobe_state(db, current_user.id)
    if state.active_outfit_id is None:
        state.active_outfit_id = outfit.id

    await db.commit()
    await db.refresh(outfit)
    return _build_outfit_detail(outfit, resolved_slots, state.active_outfit_id == outfit.id)


@router.get("/wardrobe/outfits/{outfit_id}", response_model=schemas.OutfitDetailOut)
async def read_outfit_by_id(
    outfit_id: int,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    outfit = await _get_owned_outfit(db, outfit_id, current_user.id)
    state = await _get_wardrobe_state(db, current_user.id)
    active_outfit_id = state.active_outfit_id if state else None
    return await _outfit_detail_response(db, outfit, active_outfit_id)


@router.put("/wardrobe/outfits/{outfit_id}", response_model=schemas.OutfitDetailOut)
async def replace_outfit(
    outfit_id: int,
    payload: schemas.OutfitUpdate,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    outfit = await _get_owned_outfit(db, outfit_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)

    # PUT replaces all slots; omitted slots are cleared
    requested_slots = {slot: updates.get(slot) for slot in OUTFIT_SLOTS}
    resolved_slots = await _validate_slots(db, current_user.id, requested_slots)
    _set_outfit_slots(outfit, resolved_slots)
    if "name" in updates:
        outfit.name = updates["name"]

    await db.commit()
    await db.refresh(outfit)
    state = await _get_wardrobe_state(db, current_user.id)
    active_outfit_id = state.active_outfit_id if state else None
    return _build_outfit_detail(outfit, resolved_slots, outfit.id == active_outfit_id)


@router.patch("/wardrobe/outfits/{outfit_id}", response_model=schemas.OutfitDetailOut)
async def update_outfit(
    outfit_id: int,
    payload: schemas.OutfitUpdate,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    outfit = await _get_owned_outfit(db, outfit_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)

    if "name" in updates:
        outfit.name = updates["name"]

    for slot in OUTFIT_SLOTS:
        if slot not in updates:
            continue
        resolved = await _validate_slots(db, current_user.id, {slot: updates[slot]})
        item = resolved[slot]
        setattr(outfit, f"{slot}_id", item.id if item is not None else None)

    await db.commit()
    await db.refresh(outfit)
    state = await _get_wardrobe_state(db, current_user.id)
    active_outfit_id = state.active_outfit_id if state else None
    return await _outfit_detail_response(db, outfit, active_outfit_id)


@router.delete("/wardrobe/outfits/{outfit_id}")
async def delete_outfit(
    outfit_id: int,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    outfit = await _get_owned_outfit(db, outfit_id, current_user.id)
    state = await _get_wardrobe_state(db, current_user.id)
    if state is not None and state.active_outfit_id == outfit.id:
        state.active_outfit_id = None

    await db.delete(outfit)
    await db.commit()
    return {"detail": "Outfit deleted"}


@router.post("/wardrobe/outfits/{outfit_id}/activate", response_model=schemas.OutfitDetailOut)
async def activate_outfit(
    outfit_id: int,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    outfit = await _get_owned_outfit(db, outfit_id, current_user.id)
    state = await _get_or_create_wardrobe_state(db, current_user.id)
    state.active_outfit_id = outfit.id
    await db.commit()
    await db.refresh(outfit)
    return await _outfit_detail_response(db, outfit, outfit.id)


@router.get("/wardrobe/outfit", response_model=schemas.OutfitOut)
async def read_outfit(
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    state = await _get_wardrobe_state(db, current_user.id)
    if state is None or state.active_outfit_id is None:
        return schemas.OutfitOut()

    result = await db.execute(
        select(models.Outfit).where(
            models.Outfit.id == state.active_outfit_id,
            models.Outfit.user_id == current_user.id,
        )
    )
    outfit = result.scalars().first()
    if outfit is None:
        return schemas.OutfitOut()
    return _build_outfit_response(await _outfit_slots(db, outfit))


@router.put("/wardrobe/outfit", response_model=schemas.OutfitOut)
async def save_outfit(
    payload: schemas.OutfitSlots,
    current_user: user_models.User = Depends(get_current_user),
    db: AsyncSession = Depends(database.get_db),
):
    requested_slots = payload.model_dump()
    resolved_slots = await _validate_slots(db, current_user.id, requested_slots)

    state = await _get_wardrobe_state(db, current_user.id)
    outfit: Optional[models.Outfit] = None
    if state is not None and state.active_outfit_id is not None:
        result = await db.execute(
            select(models.Outfit).where(
                models.Outfit.id == state.active_outfit_id,
                models.Outfit.user_id == current_user.id,
            )
        )
        outfit = result.scalars().first()

    has_items = any(item is not None for item in resolved_slots.values())
    if outfit is None and not has_items:
        return schemas.OutfitOut()

    if state is None:
        state = await _get_or_create_wardrobe_state(db, current_user.id)

    if outfit is None:
        outfit = models.Outfit(user_id=current_user.id, name=None)
        db.add(outfit)
        await db.flush()
        state.active_outfit_id = outfit.id

    _set_outfit_slots(outfit, resolved_slots)
    await db.commit()
    return _build_outfit_response(resolved_slots)
