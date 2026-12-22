from sqlalchemy import Column, Integer, String, ForeignKey, Boolean, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.core.database import Base


class WardrobeItem(Base):
    __tablename__ = "wardrobe_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    image = Column(String, nullable=False)
    color = Column(String, nullable=False)
    size = Column(String, nullable=False)
    brand = Column(String, nullable=False)
    last_worn = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User")


class Outfit(Base):
    __tablename__ = "outfits"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String, nullable=True)

    # Each slot references an item owned by the same user
    head_id = Column(Integer, ForeignKey("wardrobe_items.id"), nullable=True)
    top_id = Column(Integer, ForeignKey("wardrobe_items.id"), nullable=True)
    bottom_id = Column(Integer, ForeignKey("wardrobe_items.id"), nullable=True)
    feet_id = Column(Integer, ForeignKey("wardrobe_items.id"), nullable=True)
    accessories_id = Column(Integer, ForeignKey("wardrobe_items.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User")


class WardrobeState(Base):
    __tablename__ = "wardrobe_states"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    # Marks whether the initial catalog has already been seeded once for this user
    seeded = Column(Boolean, default=False, nullable=False)
    seeded_at = Column(DateTime(timezone=True), nullable=True)
    # Currently selected outfit for the user
    active_outfit_id = Column(Integer, ForeignKey("outfits.id"), nullable=True)

    user = relationship("User")
