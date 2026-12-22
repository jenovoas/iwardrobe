import os
import sqlite3
import subprocess
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parent
ALEMBIC_EXECUTABLE = Path(sys.executable).with_name("alembic")


def run_alembic(db_path: Path, *args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
    if ALEMBIC_EXECUTABLE.exists():
        command = [str(ALEMBIC_EXECUTABLE), *args]
    else:
        command = [sys.executable, "-m", "alembic", *args]

    result = subprocess.run(
        command,
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"Alembic {' '.join(args)} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_alembic_upgrade_creates_schema_on_fresh_database(tmp_path):
    db_path = tmp_path / "fresh.db"

    run_alembic(db_path, "upgrade", "head")

    connection = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {
            "users",
            "biometric_profiles",
            "wardrobe_items",
            "outfits",
            "wardrobe_states",
            "alembic_version",
        } <= tables

        outfit_columns = {row[1] for row in connection.execute("PRAGMA table_info(outfits)")}
        assert {
            "id",
            "user_id",
            "name",
            "head_id",
            "top_id",
            "bottom_id",
            "feet_id",
            "accessories_id",
        } <= outfit_columns

        state_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(wardrobe_states)")
        }
        assert "active_outfit_id" in state_columns
    finally:
        connection.close()

    # Running the upgrade again must be a reproducible no-op
    run_alembic(db_path, "upgrade", "head")


def test_alembic_upgrade_migrates_legacy_single_outfit_table(tmp_path):
    db_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(db_path)
    try:
        connection.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                email VARCHAR,
                hashed_password VARCHAR,
                full_name VARCHAR,
                is_active BOOLEAN,
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE biometric_profiles (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                face_shape VARCHAR,
                skin_tone VARCHAR,
                undertone VARCHAR,
                body_shape VARCHAR,
                height_cm FLOAT
            );
            CREATE TABLE wardrobe_items (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                name VARCHAR NOT NULL,
                category VARCHAR NOT NULL,
                image VARCHAR NOT NULL,
                color VARCHAR NOT NULL,
                size VARCHAR NOT NULL,
                brand VARCHAR NOT NULL,
                last_worn VARCHAR,
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE user_outfits (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE,
                head_id INTEGER,
                top_id INTEGER,
                bottom_id INTEGER,
                feet_id INTEGER,
                accessories_id INTEGER
            );
            CREATE TABLE wardrobe_states (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE,
                seeded BOOLEAN NOT NULL,
                seeded_at DATETIME
            );
            INSERT INTO users (id, email, hashed_password, is_active)
                VALUES (1, 'legacy@example.com', 'hashed', 1);
            INSERT INTO wardrobe_items
                (id, user_id, name, category, image, color, size, brand, last_worn)
                VALUES (10, 1, 'Camisa', 'Camisas', '/img', 'Blanco', 'M', 'Marca', NULL);
            INSERT INTO user_outfits (id, user_id, top_id) VALUES (1, 1, 10);
            INSERT INTO wardrobe_states (id, user_id, seeded) VALUES (1, 1, 1);
            """
        )
        connection.commit()
    finally:
        connection.close()

    run_alembic(db_path, "upgrade", "head")

    connection = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "user_outfits" not in tables
        assert "outfits" in tables

        outfits = connection.execute(
            "SELECT id, user_id, top_id FROM outfits"
        ).fetchall()
        assert outfits == [(1, 1, 10)]

        state = connection.execute(
            "SELECT active_outfit_id, seeded FROM wardrobe_states WHERE user_id = 1"
        ).fetchone()
        assert state == (1, 1)
    finally:
        connection.close()
