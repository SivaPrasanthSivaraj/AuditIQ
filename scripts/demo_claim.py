"""Post one DEV evaluation claim and its bill to a running ClaimGuard API and print the decision.

    python -m scripts.demo_claim --url https://<your-service>.onrender.com --index 0

DEV claims only (``data/eval_v2/dev/claims.jsonl``); their trusted context is loaded by
``scripts.deploy_bootstrap`` and by ``scripts.load_eval_context``. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def post_claim(url: str, claim_form: dict, bill: bytes, timeout: float = 120) -> dict:
    boundary = uuid.uuid4().hex
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="claim"\r\n\r\n{json.dumps(claim_form)}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="bill"; filename="bill.txt"\r\nContent-Type: text/plain\r\n\r\n').encode()
    body = head + bill + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(url.rstrip("/") + "/v1/claims/evaluate", data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--index", type=int, default=0, help="which DEV claim (0-119)")
    args = parser.parse_args()
    lines = Path("data/eval_v2/dev/claims.jsonl").read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[args.index])
    try:
        result = post_claim(args.url, record["claim_form"], Path(record["bill_text_path"]).read_bytes())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read()[:300]!r}") from exc
    print(json.dumps({key: result.get(key) for key in ("claim_id", "decision", "primary_rule_id", "reason")}, indent=2))


if __name__ == "__main__":
    main()
