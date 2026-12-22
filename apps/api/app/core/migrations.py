from pathlib import Path

from alembic import command
from alembic.config import Config


def run_migrations() -> None:
    """Apply the explicit Alembic schema migrations up to head."""
    api_root = Path(__file__).resolve().parents[2]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "alembic"))
    config.set_main_option("prepend_sys_path", str(api_root))
    command.upgrade(config, "head")
