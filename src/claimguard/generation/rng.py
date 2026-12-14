"""Independent deterministic RNG substreams.

SHA-256-derived seeds ensure that renderer changes do not reshuffle company or
history data and avoid depending on Python's randomized ``hash()``.
"""

from __future__ import annotations

import hashlib
import random
import uuid


ROOT_SEED = 20261214
NAMESPACE = uuid.UUID("13ed8784-1f37-5c94-8dd7-cbd27bb4b3ef")


def derived_seed(root_seed: int, stream: str) -> int:
    digest = hashlib.sha256(f"claimguard:{root_seed}:{stream}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def stream_rng(root_seed: int, stream: str) -> random.Random:
    return random.Random(derived_seed(root_seed, stream))


def opaque_id(kind: str, root_seed: int, index: int) -> str:
    value = uuid.uuid5(NAMESPACE, f"{root_seed}:{kind}:{index}").hex[:12].upper()
    prefixes = {
        "claim": "CLM",
        "employee": "EMP",
        "vendor": "VND",
        "trip": "TRP",
        "group": "GRP",
        "bill": "BIL",
        "approval": "APR",
    }
    return f"{prefixes[kind]}-{value}"

