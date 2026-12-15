# Deploying to Render (free tier)

`render.yaml` describes one Docker web service (`claimguard`) and one PostgreSQL database (`claimguard-db`). On first start, `scripts/render_start.sh` runs `scripts/deploy_bootstrap.py`, which applies the SQL migrations, loads the policy rules, generates and loads the 50,000-row HISTORY table (seed `20261214`, about 30 seconds in a local container capped at 512 MB) and loads the trusted context of the DEV claims. A restart detects the loaded history and skips generation. Decisions come only from the deterministic engine; the deployment runs with `LLM_PROVIDER=none` (regex extractor plus the committed LLM cache), so it needs no API key.

## Steps

1. **Give Render access to the repository.** The repository is private and owned by Member 1's account. Either make it public (the hackathon allows public or shared with the reviewers), or have the owner install the Render GitHub app on it. A fork under your own account also works; deploy from the fork and keep `main` in sync.
2. In the Render dashboard choose **New > Blueprint**, select the repository and the `main` branch, and click **Apply**. Render reads `render.yaml`, creates the free database and the web service, and starts the first build (a few minutes).
3. Open the service **Logs**. A healthy first boot prints `+ python -m scripts.migrate_database`, `load_policy_rules`, `generate_data`, `load_database`, `load_eval_context`, `bootstrap complete` and then `Application startup complete`.
4. Copy the service URL (`https://claimguard-xxxx.onrender.com`) and check it:
   - `GET <url>/health` returns `{"status": "ok", "database": "ok"}`.
   - `GET <url>/version` returns a `commit_sha` equal to the latest commit on `main` (Render sets `RENDER_GIT_COMMIT`).
   - `<url>/docs` is the interactive API reference.
5. Try a claim: `python -m scripts.demo_claim --url <url> --index 0` posts the first DEV claim with its bill and prints the decision and rule. Indexes 0 to 119 are the DEV claims. In the `/docs` page, `POST /v1/claims/evaluate` takes the same two parts: `claim` (the JSON `claim_form` of a line in `data/eval_v2/dev/claims.jsonl`) and `bill` (the file named in `bill_text_path`).
6. Put the URL at the top of `README.md` (replace the "Deployed URL" line), commit to `main`, and wait for Render to redeploy. The submission rule is that the URL serves the last commit before 18:00, so check `/version` again after the last push.

## Things to know about the free tier

- A free web service sleeps after a period without requests; the first request afterwards can take around a minute while it wakes. The free database has size and time limits: check Render's current free-tier terms before relying on it after the hackathon.
- Every push to `main` triggers a redeploy. History is not reloaded on a redeploy while the database exists.
- If the first boot fails during generation, check the logs for the last `+ python -m ...` line. Setting the environment variable `HISTORY_COUNT` to `5000` makes the boot lighter; the deployed demo then has a smaller history than the evaluation (the evaluation numbers in the README do not depend on the deployment).
- The deployment exposes the demo API without authentication. It holds only synthetic data.

## Local check of the same start command

```powershell
docker compose up -d postgres
docker build -t claimguard .
docker run --rm -p 8001:8000 -e DATABASE_URL=postgresql://claimguard:change-me@host.docker.internal:5432/claimguard -e LLM_PROVIDER=none claimguard sh scripts/render_start.sh
python -m scripts.demo_claim --url http://localhost:8001
```
