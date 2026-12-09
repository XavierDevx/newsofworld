VENV := backend/.venv/bin
.PHONY: check lint types test audit licenses frontend

check: lint types test audit licenses

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .

types:
	cd backend && .venv/bin/mypy now

test:
	cd backend && .venv/bin/pytest -q

audit:
	cd backend && .venv/bin/pip-audit --skip-editable
	cd backend && .venv/bin/pip-audit --no-deps --disable-pip -r requirements-api.txt
	cd backend && .venv/bin/pip-audit --no-deps --disable-pip -r requirements-worker.txt

licenses:
	cd backend && .venv/bin/pip-licenses --partial-match --fail-on="AGPL" --format=plain > /dev/null

# Front end: typecheck, unit tests, then Playwright (it builds the app and tests that build, accessibility included).
# Dependencies install only when missing or the lockfile changed. In a sandbox without downloaded
# browsers, set CHROMIUM_PATH to a Chromium binary.
frontend: frontend/node_modules
	cd frontend && npm run typecheck && npm test && npm run e2e

frontend/node_modules: frontend/package-lock.json
	cd frontend && npm ci
	touch frontend/node_modules
