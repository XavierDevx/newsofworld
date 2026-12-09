# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private vulnerability reporting ("Security" tab, "Report a vulnerability") on this repository.

Include what you found, how to reproduce it, and the impact you expect. This is a portfolio project maintained by one person, so there is no SLA, but reports are read and acknowledged.

## Scope

The attack surface that matters most is the code that fetches untrusted network content and the public API:

- feed and reader fetching (`backend/now/ingest.py`, `reader.py`, `netguard.py`): SSRF, redirects, response-size and time limits
- the API and OPML import (`backend/now/api.py`, `opml.py`): input validation, authentication, rate limits
- the LLM boundary (`backend/now/llm.py`, `enrich.py`): prompt injection through feed content

An independent risk review of these areas, with findings, fixes and accepted limits, is in [`docs/revisiones/`](docs/revisiones/).

## Secrets

LLM API keys and the admin token are read only from the backend environment and are never stored in the repository. CI runs `gitleaks` over the full history. If you find a committed secret, report it privately.
