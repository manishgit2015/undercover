"""The platform's settings. Each change adds a row, and the newest is in force."""

from typing import Any

from fastapi import APIRouter
from sqlalchemy import Connection, insert, select

from backend.auth import SeniorHandler
from backend.common import Database, Statement, now
from backend.configurations import allowed_models
from backend.database import handlers, load, platform_settings
from backend.models import PlatformSettings, Settings, SettingsRecord

router = APIRouter(prefix="/api")

settings_view = (
    select(platform_settings, handlers.c.name.label("changed_by"))
    .outerjoin(handlers, handlers.c.handler_id == platform_settings.c.handler_id)
    .order_by(platform_settings.c.settings_id.desc())
)


def first_settings(approval_limit: float) -> dict[str, Any]:
    """The settings the platform starts with, checked, as a row for the seed."""
    values = load("improvement.json") | {"payout_approval_limit": approval_limit}
    return Settings(**values).model_dump()


def approval_limit(db: Connection) -> float:
    """Return the largest payout that can be paid without a handler's sign-off."""
    limits = select(platform_settings.c.payout_approval_limit)
    newest = limits.order_by(platform_settings.c.settings_id.desc()).limit(1)
    return db.execute(newest).scalar_one()


def current_settings(db: Connection) -> SettingsRecord:
    """The settings in force."""
    return SettingsRecord(**db.execute(settings_view.limit(1)).mappings().one())


@router.get("/settings", operation_id="get_settings")
def get_settings(db: Statement) -> PlatformSettings:
    """Get the platform's settings, the earlier ones, and the models allowed."""
    rows = db.execute(settings_view).mappings()
    current, *earlier = [SettingsRecord(**row) for row in rows]
    return PlatformSettings(current=current, earlier=earlier, models=allowed_models())


@router.put("/settings", operation_id="change_settings")
def change_settings(
    handler: SeniorHandler, request: Settings, db: Database
) -> SettingsRecord:
    """Change the platform's settings, from the next decision and the next round."""
    values = request.model_dump() | {"handler_id": handler.handler_id}
    db.execute(insert(platform_settings).values(changed_at=now(), **values))
    return current_settings(db)
