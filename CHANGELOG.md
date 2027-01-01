# Changelog

## 1.15.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.14.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.13.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

### Fixed

- **Version test alignment**: Updated `test_health_endpoint` in `backend/tests/test_oidc.py` to expect version `1.13.0` matching the `VERSION` file.

## 1.12.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.11.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.10.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.9.1 — work-in-progress checkpoint

### Added

- **OIDC session**: Keycloak OIDC login with PKCE, state, and nonce protection. 
  Authorization-code flow with `POST /auth/auth/login` initiates PKCE-protected login,
  `POST /auth/auth/callback` exchanges code for token, and `POST /auth/auth/logout` 
  clears the session. All data endpoints (`/api/analyses`, `/api/analyses/{id}`, 
  `/api/audit`, etc.) enforce role-based access control (viewer/operator/admin).
  Implemented in `backend/app/services/auth.py`, `backend/app/api/auth_router.py`,
  `backend/app/main.py`, and `backend/app/api/routes.py`.
  Tests in `backend/tests/test_oidc.py`.

## 1.9.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.8.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.7.1 — work-in-progress checkpoint

### Added

- **Agent proposal scoring**: `POST /api/analyses/{id}/score` accepts `{"commands": [...]}` and 
  returns precision/recall against the saved analysis's grounded executable commands, plus 
  `missed`/`unexpected` lists. Pasted lines may include argv after the path; it is stripped 
  before matching. Implemented in `app/core/evaluate.py` (`score_proposal`) with tests in 
  `backend/tests/test_agent_proposal_score.py`.

## 1.7.0 — work-in-progress checkpoint
 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.6.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.5.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

### Improved

- ...
