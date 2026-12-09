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

licenses:
	cd backend && .venv/bin/pip-licenses --partial-match --fail-on="AGPL" --format=plain > /dev/null

# Front end: install, typecheck, unit tests, production build, end-to-end + accessibility (Playwright).
# In a sandbox without downloaded browsers, set CHROMIUM_PATH to a Chromium binary.
frontend:
	cd frontend && npm ci && npm run typecheck && npm test && npm run build && npm run e2e
