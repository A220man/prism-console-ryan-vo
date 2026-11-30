"""Catalog, history, evaluation, and replay routes."""
from typing import Any

from fastapi import APIRouter, Body, Request, Depends
from fastapi.responses import JSONResponse

from app.services.auth import require_role

from app.core.catalog import bind_argv, propose, require_page
from app.core.errors import CatalogError
from app.core.evaluate import run_evaluation, score_proposal
from app.core.samples import PYTHON_SAMPLE, SURFACE_SAMPLE
from app.core.version import read_version
from app.models.schemas import analysis_response, audit_response, export_payload
from app.services.llm_advisory import explain_bind_failure

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": read_version()}


@router.get("/sample")
def sample(kind: str = "surfaces") -> dict:
    if kind == "surfaces":
        return SURFACE_SAMPLE
    if kind == "python":
        return PYTHON_SAMPLE
    raise CatalogError("sample kind must be surfaces or python", "kind")


@router.get("/evaluation")
def evaluation() -> dict:
    return run_evaluation()


@router.post("/analyses")
def create_analysis(request: Request, payload: Any = Body(...), _user: dict = Depends(require_role("operator", "admin"))) -> dict:
    result, inventory = propose(payload)
    record = request.app.state.store.create_analysis(result, inventory)
    return analysis_response(record, include_commands=True)


@router.get("/analyses")
def list_analyses(
    request: Request,
    application: str = "",
    limit: int = 20,
    offset: int = 0,
    _user: dict = Depends(require_role("viewer", "operator", "admin")),
) -> dict:
    limit, offset = require_page(limit, offset)
    records, total = request.app.state.store.list_analyses(application.strip(), limit, offset)
    return {
        "items": [analysis_response(record, include_commands=False) for record in records],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/analyses/{analysis_id}", response_model=None)
def get_analysis(request: Request, analysis_id: int, _user: dict = Depends(require_role("viewer", "operator", "admin"))) -> dict | JSONResponse:
    record = request.app.state.store.get_analysis(analysis_id)
    if record is None:
        return _missing()
    return analysis_response(record, include_commands=True)


@router.get("/analyses/{analysis_id}/export", response_model=None)
def export_analysis(request: Request, analysis_id: int, _user: dict = Depends(require_role("operator", "admin"))) -> dict | JSONResponse:
    record = request.app.state.store.get_analysis(analysis_id)
    if record is None:
        return _missing()
    request.app.state.store.record_export(analysis_id, record["application"])
    return export_payload(record)


@router.post("/analyses/{analysis_id}/replay", response_model=None)
def replay_argv(
    request: Request,
    analysis_id: int,
    argv: list[str] = Body(...),
    command_path: str = Body(...),
    generator: str = Body("grounded"),
    _user: dict = Depends(require_role("operator", "admin")),
) -> dict | JSONResponse:
    """Replay a user-supplied argv against a saved command."""
    record = request.app.state.store.get_analysis(analysis_id)
    if record is None:
        return _missing()

    result = record["result"]
    generator_name = "grounded" if generator == "grounded" else "thin"
    generator_data = result.get(generator_name, {})
    commands = generator_data.get("commands", [])

    # Get the inventory to look up surface params
    inventory = record["inventory"]
    surfaces_by_id = {s["id"]: s for s in inventory.get("surfaces", [])}

    for command in commands:
        if command["path"] == command_path:
            # Get params from the surface
            surface_id = command.get("surface_id")
            if surface_id and surface_id in surfaces_by_id:
                params = surfaces_by_id[surface_id].get("params", [])
            else:
                # For commands without surface_id, no params available
                params = []
            bound, reasons = bind_argv(params, argv)
            return {
                "command_path": command_path,
                "generator": generator_name,
                "bound": bound,
                "reasons": reasons,
                "success": len(reasons) == 0,
            }
    return JSONResponse(status_code=404, content={"error": "command not found", "field": "command_path"})


@router.post("/analyses/{analysis_id}/advisory", response_model=None)
def advisory_argv(
    request: Request,
    analysis_id: int,
    argv: list[str] = Body(...),
    _user: dict = Depends(require_role("operator", "admin")),
) -> dict | JSONResponse:
    """Return an LLM advisory explanation of a bind failure.

    When ``LLM_API_KEY`` is set the configured provider is queried; otherwise
    an error is returned.  Missing or failing provider calls return an error
    and do not invent a successful explanation.
    """
    record = request.app.state.store.get_analysis(analysis_id)
    if record is None:
        return _missing()

    inventory = record["inventory"]
    surfaces = inventory.get("surfaces", [])

    result = explain_bind_failure(argv, surfaces)
    if "advisory" in result:
        return {"advisory": result["advisory"]}
    return JSONResponse(status_code=502, content={"error": result["error"]})


@router.post("/analyses/{analysis_id}/score", response_model=None)
def score_agent_commands(
    request: Request,
    analysis_id: int,
    commands: list[str] = Body(..., embed=True),
    _user: dict = Depends(require_role("operator", "admin")),
) -> dict | JSONResponse:
    """Score a pasted command list against a saved analysis's grounded commands."""
    record = request.app.state.store.get_analysis(analysis_id)
    if record is None:
        return _missing()
    scored = score_proposal(commands, record["result"]["grounded"]["commands"])
    return {"analysis_id": analysis_id, **scored}


@router.get("/audit")
def list_audit(request: Request, limit: int = 20, offset: int = 0, _user: dict = Depends(require_role("viewer", "operator", "admin"))) -> dict:
    limit, offset = require_page(limit, offset)
    items, total = request.app.state.store.list_audit(limit, offset)
    return audit_response(items, total, limit, offset)


def _missing() -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": "analysis not found", "field": "id"})


