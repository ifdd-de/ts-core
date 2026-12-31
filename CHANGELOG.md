# Changelog

The version scheme follows the other IFDD repositories: `YY.MM.XY`, X is the
variant (0 development/demo, 1 first production variant, …), Y the attempt;
releases before 26.11.11 followed `YY.MM.N`.

## [26.12.14] - 2026-12-31

- Version aligned across all ifdd-de repositories (26.12.14).
- FastAPI 0.170 (from 0.167) and uvicorn 0.58; tested with VictoriaMetrics
  v1.159.0.

## [26.12.13] - 2026-12-31

- Version aligned across all ifdd-de repositories (26.12.13).

## [26.12.12] - 2026-12-13

- Version aligned across all ifdd-de repositories (26.12.12).
- VictoriaMetrics integration test: `force_flush` by POST with a check of
  the answer (v1.158.0 refuses GET); the CI uses VictoriaMetrics v1.158.0.
- New test: a property with several applicable units (W and kW).
- Version scheme in the texts: `YY.MM.XY` (before `YY.MM.N`).
- Bounds hold in the unit of `qudt:hasUnit` of the property. A value in
  another applicable unit (kW where the bounds are in W, °C where they are in
  K) is converted with `qudt:conversionMultiplier`/`qudt:conversionOffset` of
  the unit service before the comparison; new module `units`, new setting
  `IFDD_UNIT_URL` (default `http://unit/v1`). The unit service is asked only
  when the units differ. A unit without conversion gives 422, an unreachable
  unit service 502. Bounds without `qudt:hasUnit` are compared as before.
- `PropertyRule` has `bounds_unit`, `check_unit` and `check_bounds`; `check`
  keeps its behaviour (no conversion).

## [26.12.11] - 2026-12-11

- Version aligned across all ifdd-de repositories (26.12.11).
- FastAPI `>=0.167.0,<0.168.0` (before `<0.163.0`).
- CI measures the coverage, lower bound 95 % (`[tool.coverage]` in
  `pyproject.toml`).

## [26.11.11] - 2026-11-24

- Version aligned across all ifdd-de repositories (26.11.11); no change of
  the code or of the dependencies.
- CI: GitHub Actions pinned to commit SHAs (version as comment),
  `persist-credentials: false` on every checkout.

## [26.11.1] - 2026-11-14

- Package metadata: maintainers `ifdd.de contributors <maintainers@ifdd.de>`
  and project URLs (homepage https://ifdd.de/packages/, repository). PyPI shows
  them from this release on.
- Documentation check without `sphinxcontrib-mermaid`; the pages have no
  diagrams.

## [26.10.3] - 2026-10-30

- FastAPI 0.162.0: `fastapi>=0.162.0,<0.163.0` (was `>=0.142.2,<0.151.0`).
  FastAPI itself now depends on `opentelemetry-api`.
- Lower bounds raised to the current releases: pydantic 2.14.2,
  pydantic-settings 2.16.2 (was 2.15), cachetools 7.2.7; development: pytest
  9.2.0 (`~=9.2.0`), pytest-asyncio 1.4.1.
- CI: VictoriaMetrics v1.155.0 (was v1.153.0) for the integration tests, the
  version of the ts template.
- Version 26.10.3, also in the example of `/version`.
- Documentation check: Sphinx 9.2.0 (`tests/docs/requirements.txt`).

## [26.10.2] - 2026-10-23

First version.

- Application factory `create_app`; all endpoints below `IFDD_TS_API_PATH`
  (default `/tsapi`).
- `GET /stores`, `GET /stores/{store}/series`, `GET /stores/{store}/samples`
  (latest sample at or before `at`), `GET /stores/{store}/samples/range`,
  `POST /stores/{store}/samples`, `POST /stores/{store}/samples/batch`;
  `GET /version`, `GET /whoami`.
- Stores as label `ifdd_store`, kept apart with VictoriaMetrics'
  `extra_label`; access by the roles `ifdd_ts_ro`/`ifdd_ts_rw` and store
  patterns (client roles with a dot) of the client `ifdd-ts-api`.
- Every sample is checked against the vocabulary of its property in the type
  service (property defined, applicable unit, bounds).
- Times as ISO 8601 with offset, millisecond precision.
- Swagger UI and ReDoc served from the package, without inline script and
  without OAuth2 login (bearer token only).
