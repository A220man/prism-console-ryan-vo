"""Keycloak OIDC authentication routes for Prism Console."""

from typing import Any

from fastapi import APIRouter, Body, Depends, Request, Response, status
from fastapi.responses import JSONResponse

from app.services.auth import (
    oidc_login,
    oidc_callback,
    oidc_logout,
    require_role,
    _get_current_user,
    _get_current_roles,
)

router = APIRouter(prefix="/auth", tags=["oidc"])


@router.get("/login")
async def login(request: Request) -> Response:
    """Initiate Keycloak OIDC login with PKCE."""
    return await oidc_login(request)


@router.post("/callback")
async def callback(request: Request, response: Response) -> dict:
    """Handle Keycloak OIDC callback."""
    return await oidc_callback(request, response)


@router.post("/logout")
async def logout(request: Request, response: Response) -> Response:
    """Handle OIDC logout, clear session, redirect to Keycloak."""
    return await oidc_logout(request, response)


@router.get("/me")
async def me(request: Request) -> dict:
    """Return current user info."""
    user = _get_current_user(request)
    if user is None:
        return {"authenticated": False}
    return {"authenticated": True, "user": user}
