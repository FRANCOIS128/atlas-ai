# Quality checks

The [push and pull request workflow](../.github/workflows/ci.yml) uses disposable Ubuntu runners with read-only repository permissions and no persisted checkout credentials. It never loads a model, invokes a paid API or uploads a journal. The jobs run independently.

| Job | Commands in order | Boundaries |
| --- | --- | --- |
| unit | `make setup`, `make lint`, `make test-unit`, `make replay` | No services needed. Replays the development rankings and both provisional smoke records. |
| integration | `make setup`, `make db`, `make schema-check`, `make test-integration`, `make permission-check` | Fresh database services and real migrations. Python tests include worker processes and local model doubles. Three opt-in live cases stay skipped here. |
| reader | `make web-setup`, `make web-types`, `make web-tests`, `make web-build`, `make setup`, `make db`, `make schema-check`, `make browser-smoke` | Node, locked Playwright and installed Chrome. Production Next.js, isolated FastAPI login and persistence, plus controlled network and citation fixtures. |

The Python jobs partition tests by module. New tests default to the integration job. The local `make test` runs all three Python groups together. A failed check stays failed. On service errors, `make service-report` prints container status and probes the database revision, vector extension, Redis and MinIO. It omits environment values, request bodies and raw database errors. Use `make stop` after local checks on a dedicated project.

The live suite runs only on a trusted development machine with both [local models](STARTUP.md). Use `make test-real` to include the three opt-in cases and `make reader-check` to exercise the actual models from two browser viewports. The [recorder demo](SHOWCASE.md) separately exercises the containerized web, API and worker setup. These checks provide different evidence from browser fixtures in CI.
