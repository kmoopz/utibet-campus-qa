"""Shared FastAPI dependencies."""

from __future__ import annotations

import secrets
from typing import Iterator

from fastapi import Header, HTTPException, Request
from sqlalchemy.orm import Session

from ..config import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_database(request: Request):
    return request.app.state.db


def get_agent(request: Request):
    return request.app.state.agent


def get_db(request: Request) -> Iterator[Session]:
    database = request.app.state.db
    with database.session() as session:
        yield session


def require_admin(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="x-admin-token"),
) -> None:
    settings: Settings = request.app.state.settings
    if not settings.admin_token:
        return
    if not x_admin_token or not secrets.compare_digest(settings.admin_token, x_admin_token):
        raise HTTPException(status_code=401, detail="A valid x-admin-token is required")
