#!/bin/sh
# Render start command: prepare the database, then serve the API.
set -e
python -m scripts.deploy_bootstrap
exec uvicorn claimguard.api.app:app --host 0.0.0.0 --port "${PORT:-8000}"
