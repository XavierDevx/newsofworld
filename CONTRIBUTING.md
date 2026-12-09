# Contributing

NOW is a portfolio project, **source-available under PolyForm Noncommercial 1.0.0**. You may study and improve it for noncommercial purposes. Contributions are welcome.

## Before sending a change

1. Open an issue first if the change is large (it touches the schema, the public API, the source registry, or more than one module).
2. Sign off your commits under the DCO (`git commit -s`): you certify that you have the right to contribute that code under the project's license.
3. Do not include third-party article text in the repository.
4. To **add a source** to the registry, provide its country, type, ownership or funding, a plain-text editorial line, and its access policy (`link_only`, `reader_transient` or `reader_licensed`). For `reader_licensed`, link the license that permits republishing.
5. Changes to ingestion, data or source policy need tests, including concurrency.
6. Run `make check` before opening a pull request (lint, types, tests, dependency audit, license gate).

## Commercial use

Not permitted under this license. If you want to use NOW commercially, contact the author for a separate license.

## Reporting vulnerabilities

Do not open a public issue for security problems. See [SECURITY.md](SECURITY.md).
