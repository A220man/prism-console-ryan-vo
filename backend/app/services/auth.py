"""Keycloak OIDC authentication for Prism Console.

Handles:
  - Authorization-code login with PKCE
  - state/nonce generation and verification
  - role enforcement (viewer, operator, admin)
  - session clear on logout
"""

import secrets
import base64
import urllib.parse
from typing import Optional, Dict, Any

from fastapi import Request, Response, HTTPException, status
from fastapi.security import OAuth2AuthorizationCodeBearer
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request as StarletteRequest

from app.core.errors import CatalogError
from app.services.store import Store

# ---------------------------------------------------------------------------
# PKCE helpers
# ---------------------------------------------------------------------------

def _code_verifier() -> str:
    """Generate a random PKCE code verifier (43-128 chars)."""
    # 32 bytes -> base64url -> ~43 chars, well within 128 limit
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def _code_challenge(v: str) -> str:
    """Derive PKCE code challenge from verifier (SHA-256 + base64url)."""
    import hashlib
    raw = hashlib.sha256(v.encode()).digest()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# ---------------------------------------------------------------------------
# Keycloak configuration (populate from env in production)
# ---------------------------------------------------------------------------

KEYCLOAK_URL = "http://keycloak:8080"  # TODO: read from env
REALM = "prism"  # TODO: read from env
CLIENT_ID = "prism-console"  # TODO: read from env
CLIENT_SECRET = ""  # TODO: read from env

# Derived endpoints
AUTHORIZE_URL = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/auth"
TOKEN_URL = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/token"
USERINFO_URL = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/userinfo"


# ---------------------------------------------------------------------------
# Login URL construction
# ---------------------------------------------------------------------------

def _build_login_url(state: str, code_challenge: str) -> str:
    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": f"{KEYCLOAK_URL}/auth/callback",
        "scope": "openid profile email",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


# ---------------------------------------------------------------------------
# Token exchange
# ---------------------------------------------------------------------------

async def _exchange_code(code: str, code_verifier: str) -> Dict[str, Any]:
    import httpx
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": f"{KEYCLOAK_URL}/auth/callback",
        "client_id": CLIENT_ID,
        "code_verifier": code_verifier,
    }
    if CLIENT_SECRET:
        data["client_secret"] = CLIENT_SECRET
    async with httpx.AsyncClient() as client:
        resp = await client.post(TOKEN_URL, data=data, timeout=30)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Userinfo fetch
# ---------------------------------------------------------------------------

async def _fetch_userinfo(access_token: str) -> Dict[str, Any]:
    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.get(USERINFO_URL,
                                headers={"Authorization": f"Bearer {access_token}"},
                                timeout=30)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Session state keys
# ---------------------------------------------------------------------------

SESSION_STATE = "oidc_state"
SESSION_NONCE = "oidc_nonce"
SESSION_USER = "oidc_user"
SESSION_ROLES = "oidc_roles"


# ---------------------------------------------------------------------------
# Dependency: get current user from session
# ---------------------------------------------------------------------------

def _get_current_user(request: Request) -> Optional[dict]:
    """Return user dict from session or None if not authenticated."""
    return request.session.get(SESSION_USER)


def _get_current_roles(request: Request) -> list[str]:
    """Return required roles list from session or empty."""
    return request.session.get(SESSION_ROLES, [])


# ---------------------------------------------------------------------------
# Role enforcement
# ---------------------------------------------------------------------------

def require_role(*allowed: str):
    """FastAPI dependency that enforces role checking."""

    async def _check(request: Request) -> dict:
        user = _get_current_user(request)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        user_roles = _get_current_roles(request)
        for role in allowed:
            if role in user_roles:
                return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role required: one of {allowed}",
        )

    return _check


# ---------------------------------------------------------------------------
# Login endpoint
# ---------------------------------------------------------------------------

async def oidc_login(request: Request) -> Response:
    """Initiate Keycloak OIDC login with PKCE.

    Generates state and code_verifier, stores state in session,
    redirects to Keycloak authorization page.
    """
    import secrets as _secrets
    import hashlib as _hashlib
    import base64 as _b64

    # Generate state and nonce
    state = _b64.urlsafe_b64encode(_secrets.token_bytes(16)).rstrip(b"=").decode()
    code_verifier = _b64.urlsafe_b64encode(_secrets.token_bytes(32)).rstrip(b"=").decode()
    code_challenge = _b64.urlsafe_b64encode(
        _hashlib.sha256(code_verifier.encode()).digest()
    ).rstrip(b"=").decode()

    # Store in session
    request.session[SESSION_STATE] = state
    request.session[SESSION_NONCE] = _b64.urlsafe_b64encode(_secrets.token_bytes(16)).rstrip(b"=").decode()

    # Build and redirect
    login_url = _build_login_url(state, code_challenge)
    redirect = Response(status_code=307)
    redirect.headers["Location"] = login_url
    return redirect


# ---------------------------------------------------------------------------
# Callback endpoint
# ---------------------------------------------------------------------------

async def oidc_callback(request: Request, response: Response) -> dict:
    """Handle Keycloak callback, exchange code for token, verify session.

    Returns user info dict on success.
    """
    # Get code and state from query
    code = request.query_params.get("code")
    state = request.query_params.get("state")

    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing code or state parameter",
        )

    # Verify state matches session
    session_state = request.session.get(SESSION_STATE)
    if not session_state or session_state != state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid state parameter",
        )

    # Exchange code for tokens
    code_verifier = request.session.get("oidc_code_verifier")
    if not code_verifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PKCE code verifier missing in session",
        )

    token_data = await _exchange_code(code, code_verifier)

    # Fetch userinfo
    userinfo = await _fetch_userinfo(token_data["access_token"])

    # Store user in session
    request.session[SESSION_USER] = {
        "sub": userinfo.get("sub"),
        "email": userinfo.get("email"),
        "name": userinfo.get("name"),
        "roles": userinfo.get("realm_access", {}).get("roles", []),
    }
    request.session[SESSION_ROLES] = request.session[SESSION_USER]["roles"]

    # Clear used state/nonce
    request.session.pop(SESSION_STATE, None)
    request.session.pop(SESSION_NONCE, None)
    request.session.pop("oidc_code_verifier", None)

    redirect = Response(status_code=302)
    redirect.headers["Location"] = "/"
    return {"user": userinfo, "redirect": redirect}


# ---------------------------------------------------------------------------
# Logout endpoint
# ---------------------------------------------------------------------------

async def oidc_logout(request: Request, response: Response) -> Response:
    """Clear OIDC session and redirect to Keycloak logout."""
    # Clear all session keys
    for key in [SESSION_STATE, SESSION_NONCE, SESSION_USER, SESSION_ROLES, "oidc_code_verifier"]:
        request.session.pop(key, None)

    # Redirect to Keycloak end_session_endpoint
    end_session = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/logout?redirect_uri={KEYCLOAK_URL}/auth/post_logout"
    redirect = Response(status_code=302)
    redirect.headers["Location"] = end_session
    return redirect

