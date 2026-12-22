from typing import Optional, Literal
from pydantic import BaseModel

ClothingCategory = Literal["Camisas", "Pantalones", "Zapatos", "Abrigos", "Accesorios"]


class WardrobeItemBase(BaseModel):
    name: str
    category: ClothingCategory
    image: str
    color: str
    size: str
    brand: str
    last_worn: Optional[str] = None


class WardrobeItemCreate(WardrobeItemBase):
    pass


class WardrobeItemUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[ClothingCategory] = None
    image: Optional[str] = None
    color: Optional[str] = None
    size: Optional[str] = None
    brand: Optional[str] = None
    last_worn: Optional[str] = None


class WardrobeItemOut(WardrobeItemBase):
    id: int
    user_id: int

    model_config = {
        "from_attributes": True
    }


class OutfitSlots(BaseModel):
    head: Optional[int] = None
    top: Optional[int] = None
    bottom: Optional[int] = None
    feet: Optional[int] = None
    accessories: Optional[int] = None

    model_config = {
        "extra": "forbid"
    }


class OutfitOut(BaseModel):
    head: Optional[WardrobeItemOut] = None
    top: Optional[WardrobeItemOut] = None
    bottom: Optional[WardrobeItemOut] = None
    feet: Optional[WardrobeItemOut] = None
    accessories: Optional[WardrobeItemOut] = None


class WardrobeSeed(BaseModel):
    items: list[WardrobeItemCreate]
