"""Dependencies the endpoints receive through ``Depends`` so tests can replace them."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from claimguard.extraction import extract_bill
from claimguard.policy import load_policy
from claimguard.services.evaluation import ClaimEvaluationService


def policy_path() -> Path:
    return Path(os.getenv("POLICY_PATH", "policies/v1.yaml"))


@lru_cache(maxsize=1)
def get_service() -> ClaimEvaluationService:
    return ClaimEvaluationService(policy_path())


def get_extractor():
    return extract_bill


@lru_cache(maxsize=1)
def get_policy():
    return load_policy(policy_path())
