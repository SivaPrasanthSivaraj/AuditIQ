"""ClaimGuard HTTP API.

Decisions come only from the deterministic policy engine. When the database (claim history) is
unavailable the API answers 503 and never a decision, so a failure cannot turn into an approval.
Logs carry the claim id, decision, rule id and timing only, never bill text or personal data.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
import time
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from claimguard.api.deps import get_extractor, get_policy, get_service
from claimguard.api.version import commit_sha, extractor_description
from claimguard.contracts import ClaimForm
from claimguard.db.connection import transaction
from claimguard.db.repository import ClaimRepository
from claimguard.extraction.llm import LLMError, LLMUnavailable
from claimguard.retrieval import PolicyRetriever

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("claimguard.api")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_SUFFIXES = {".txt", ".pdf"}
CLAIM_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
HISTORY_UNAVAILABLE = "Claim was not decided because history is unavailable."

app = FastAPI(title="ClaimGuard API", version=os.getenv("APP_VERSION", "0.2.0"))


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: object):
        self.status, self.code, self.detail = status, code, detail


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"error": exc.code, "detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "invalid_request", "detail": [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]})


@app.get("/health")
def health() -> JSONResponse:
    try:
        with transaction() as connection:
            connection.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001 - any failure means "degraded"; log the type only
        log.warning("health check failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})
    return JSONResponse(content={"status": "ok", "database": "ok"})


@app.get("/version")
def version() -> dict:
    policy = get_policy()
    return {"commit_sha": commit_sha(), "app_version": app.version, "policy_version": policy.version, "engine": "rules-v1", "extractor": extractor_description()}


@app.post("/v1/claims/evaluate")
def evaluate(claim: str = Form(...), bill: UploadFile = File(...), service=Depends(get_service), extractor=Depends(get_extractor)) -> dict:
    started = time.perf_counter()
    try:
        form = ClaimForm.model_validate_json(claim)
    except ValidationError as exc:
        raise ApiError(422, "invalid_claim", [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors(include_url=False)]) from exc
    suffix = Path(bill.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ApiError(422, "unsupported_file_type", "Only .txt and .pdf bills are accepted.")
    data = bill.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "file_too_large", f"Bills are limited to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(data)
        temp_path = Path(handle.name)
    try:
        try:
            extracted = extractor(temp_path, category_hint=form.category, mode=os.getenv("EXTRACTION_MODE", "auto"))
        except ValueError as exc:
            raise ApiError(422, "unreadable_bill", str(exc)) from exc
        except (LLMUnavailable, LLMError) as exc:
            raise ApiError(503, "extractor_unavailable", "Claim was not decided because bill extraction is unavailable.") from exc
    finally:
        temp_path.unlink(missing_ok=True)
    try:
        result = service.evaluate_and_persist(form, extracted, document_bytes=data)
    except (RuntimeError, psycopg.OperationalError) as exc:
        log.error("claim %s not decided: %s", form.claim_id, type(exc).__name__)
        raise ApiError(503, "history_unavailable", HISTORY_UNAVAILABLE) from exc
    log.info("claim=%s decision=%s rule=%s ms=%d", result.claim_id, result.decision, result.primary_rule_id, (time.perf_counter() - started) * 1000)
    return result.model_dump(mode="json")


@app.get("/v1/claims/{claim_id}")
def get_claim(claim_id: str) -> dict:
    if not CLAIM_ID.match(claim_id):
        raise ApiError(422, "invalid_claim_id", "claim_id must be 1-64 letters, digits, '-' or '_'.")
    try:
        with transaction() as connection:
            result = ClaimRepository(connection).existing_decision(claim_id)
            if result is not None:
                cited = PolicyRetriever(connection).rule(result.primary_rule_id, result.policy_version)
                if cited is not None:
                    result = result.model_copy(update={"cited_rule": cited})
    except (RuntimeError, psycopg.OperationalError) as exc:
        raise ApiError(503, "history_unavailable", "The decision store is unavailable.") from exc
    if result is None:
        raise ApiError(404, "not_found", f"No decision for claim {claim_id}.")
    return result.model_dump(mode="json")


@app.get("/v1/policy/rules")
def policy_rules(category: str | None = Query(default=None, pattern="^(FOOD|CAB|HOTEL|TRAIN)$")) -> dict:
    policy = get_policy()
    rules = []
    for rule in policy.rules:
        categories = rule.categories if isinstance(rule.categories, list) else [rule.categories]
        values = [getattr(item, "value", item) for item in categories]
        if category and "ALL" not in values and category not in values:
            continue
        rules.append({"id": rule.id, "title": rule.title, "description": rule.description, "categories": values, "enabled": rule.enabled})
    return {"version": policy.version, "rules": rules}
