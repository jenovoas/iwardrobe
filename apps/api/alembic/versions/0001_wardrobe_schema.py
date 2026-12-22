"""wardrobe items, outfits and active outfit selection

Revision ID: 0001_wardrobe_schema
Revises:
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_wardrobe_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_columns(bind, table_name: str) -> set[str]:
    inspector = sa.inspect(bind)
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(), nullable=True),
            sa.Column("hashed_password", sa.String(), nullable=True),
            sa.Column("full_name", sa.String(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_users_id", "users", ["id"], unique=False)
        op.create_index("ix_users_email", "users", ["email"], unique=True)
        tables.add("users")

    if "biometric_profiles" not in tables:
        op.create_table(
            "biometric_profiles",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("face_shape", sa.String(), nullable=True),
            sa.Column("skin_tone", sa.String(), nullable=True),
            sa.Column("undertone", sa.String(), nullable=True),
            sa.Column("body_shape", sa.String(), nullable=True),
            sa.Column("height_cm", sa.Float(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_biometric_profiles_id", "biometric_profiles", ["id"], unique=False)
        tables.add("biometric_profiles")

    if "wardrobe_items" not in tables:
        op.create_table(
            "wardrobe_items",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("category", sa.String(), nullable=False),
            sa.Column("image", sa.String(), nullable=False),
            sa.Column("color", sa.String(), nullable=False),
            sa.Column("size", sa.String(), nullable=False),
            sa.Column("brand", sa.String(), nullable=False),
            sa.Column("last_worn", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wardrobe_items_id", "wardrobe_items", ["id"], unique=False)
        op.create_index("ix_wardrobe_items_user_id", "wardrobe_items", ["user_id"], unique=False)
        tables.add("wardrobe_items")

    if "outfits" not in tables:
        op.create_table(
            "outfits",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("head_id", sa.Integer(), nullable=True),
            sa.Column("top_id", sa.Integer(), nullable=True),
            sa.Column("bottom_id", sa.Integer(), nullable=True),
            sa.Column("feet_id", sa.Integer(), nullable=True),
            sa.Column("accessories_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["accessories_id"], ["wardrobe_items.id"]),
            sa.ForeignKeyConstraint(["bottom_id"], ["wardrobe_items.id"]),
            sa.ForeignKeyConstraint(["feet_id"], ["wardrobe_items.id"]),
            sa.ForeignKeyConstraint(["head_id"], ["wardrobe_items.id"]),
            sa.ForeignKeyConstraint(["top_id"], ["wardrobe_items.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_outfits_id", "outfits", ["id"], unique=False)
        op.create_index("ix_outfits_user_id", "outfits", ["user_id"], unique=False)
        tables.add("outfits")

    if "wardrobe_states" not in tables:
        op.create_table(
            "wardrobe_states",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("seeded", sa.Boolean(), nullable=False),
            sa.Column("seeded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("active_outfit_id", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["active_outfit_id"], ["outfits.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wardrobe_states_id", "wardrobe_states", ["id"], unique=False)
        op.create_index("ix_wardrobe_states_user_id", "wardrobe_states", ["user_id"], unique=True)
        tables.add("wardrobe_states")
    else:
        columns = _table_columns(bind, "wardrobe_states")
        if "active_outfit_id" not in columns:
            op.add_column("wardrobe_states", sa.Column("active_outfit_id", sa.Integer(), nullable=True))

    # Migrate the legacy single-outfit table from the first iteration, if present
    if "user_outfits" in tables:
        legacy_rows = bind.execute(
            sa.text(
                "SELECT user_id, head_id, top_id, bottom_id, feet_id, accessories_id "
                "FROM user_outfits"
            )
        ).mappings().all()

        for row in legacy_rows:
            bind.execute(
                sa.text(
                    "INSERT INTO outfits "
                    "(user_id, name, head_id, top_id, bottom_id, feet_id, accessories_id) "
                    "VALUES (:user_id, :name, :head_id, :top_id, :bottom_id, :feet_id, :accessories_id)"
                ),
                {
                    "user_id": row["user_id"],
                    "name": None,
                    "head_id": row["head_id"],
                    "top_id": row["top_id"],
                    "bottom_id": row["bottom_id"],
                    "feet_id": row["feet_id"],
                    "accessories_id": row["accessories_id"],
                },
            )
            outfit_id = bind.execute(sa.text("SELECT last_insert_rowid()")).scalar_one()

            state_exists = bind.execute(
                sa.text("SELECT id FROM wardrobe_states WHERE user_id = :user_id"),
                {"user_id": row["user_id"]},
            ).scalar_one_or_none()
            if state_exists is None:
                bind.execute(
                    sa.text(
                        "INSERT INTO wardrobe_states (user_id, seeded, active_outfit_id) "
                        "VALUES (:user_id, 0, :outfit_id)"
                    ),
                    {"user_id": row["user_id"], "outfit_id": outfit_id},
                )
            else:
                bind.execute(
                    sa.text(
                        "UPDATE wardrobe_states SET active_outfit_id = :outfit_id "
                        "WHERE user_id = :user_id"
                    ),
                    {"user_id": row["user_id"], "outfit_id": outfit_id},
                )

        op.drop_table("user_outfits")


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "wardrobe_states" in tables:
        op.drop_table("wardrobe_states")
    if "outfits" in tables:
        op.drop_table("outfits")
    if "wardrobe_items" in tables:
        op.drop_table("wardrobe_items")
