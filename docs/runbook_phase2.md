# Phase 2 verification commands — run by the team

The coding agent did not execute these commands. Run them from `E:\College\Sem 7\CDOT\claimguard` and return full output, including warnings and failures.

## 1. Install/update the isolated environment

```powershell
Set-Location "E:\College\Sem 7\CDOT\claimguard"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
$env:PYTHONPATH = (Resolve-Path ".\src").Path
```

If `.venv` already exists, activate it and run only the editable install.

## 2. Unit and code-contract tests

```powershell
python -m pytest -q -p no:cacheprovider --ignore=tests/integration
```

## 3. Start and migrate PostgreSQL

```powershell
Copy-Item .env.example .env
docker compose up -d postgres
$env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
python -m scripts.migrate_database
```

The `.env.example` password is disposable local-demo configuration. Change it for any nonlocal environment.

## 4. Load the frozen 50,000-row HISTORY split

```powershell
python -m scripts.load_database --split HISTORY
```

The loader ignores DEV/TEST rows and all label fields.

## 5. PostgreSQL integration tests

```powershell
$env:RUN_POSTGRES_TESTS = "1"
python -m pytest -q -p no:cacheprovider tests/integration
```

## 6. Optional unlabelled DEV smoke evaluation

This writes one DEV claim, decision, status event, accepted key if applicable, and audit record. It does not read any label file.

```powershell
python -m scripts.smoke_phase2
```

Do not run any TEST prediction or scoring command in Phase 2. Do not open `data/generated/private/test_labels.jsonl`.

