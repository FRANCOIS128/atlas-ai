# Quality checks

The [push and pull request workflow](../.github/workflows/ci.yml) uses disposable Ubuntu runners with read-only repository permissions and no persisted checkout credentials. It never loads a model, invokes a paid API or uploads a journal. The jobs run independently.

| Job | Commands in order | Boundaries |
| --- | --- | --- |
| unit | `make setup`, `make lint`, `make test-unit`, `make replay` | No services needed. Replays the development rankings and both provisional smoke records. |
| integration | `make setup`, `make db`, `make schema-check`, `make test-integration`, `make permission-check` | Fresh database services and real migrations. Python tests include worker processes and local model doubles. Three opt-in live cases stay skipped here. |
| reader | `make web-setup`, `make web-types`, `make web-tests`, `make web-build`, `make setup`, `make db`, `make schema-check`, `make browser-smoke` | Node, locked Playwright and installed Chrome. Production Next.js, isolated FastAPI login and persistence, plus controlled network and citation fixtures. |

The reader job also runs the [anonymous reader checks](PUBLIC_DEMO.md#test-the-reader) with synthetic responses on loopback. The live deployment check consumes shared requests and is opt-in. CI has no deployment credentials.

The Python jobs partition tests by module. New tests default to the integration job. The local `make test` runs all three Python groups together. A failed check stays failed. On service errors, `make service-report` prints container status and probes the database revision, vector extension, Redis and MinIO. It omits environment values, request bodies and raw database errors. Use `make stop` after local checks on a dedicated project.

The live suite runs only on a trusted development machine with both [local models](STARTUP.md). Use `make test-real` to include the three opt-in cases and `make reader-check` to exercise the actual models from two browser viewports. The [recorder demo](SHOWCASE.md) separately exercises the containerized web, API and worker setup. These checks provide different evidence from browser fixtures in CI.

## Bilingual reader

The App Router reads the host-only `atlas_locale` preference for the initial document, title and description. Missing or unknown values resolve to English. `LanguageProvider` uses that same value for hydration. It updates the cookie and page metadata in place without remounting the workspace. The preference contains no account or session value.

Keep UI strings in the paired resources under `web/lib/i18n/`. Add the English key first, supply the matching Chinese entry and use `useLanguage()` for text and formatting. Use named placeholders, pass numbers as numbers and choose count variants with the locale's plural rules. Keep status keys in state so pending operations can change labels without restarting. Treat uploaded text and model output as content.

- `make web-tests` checks keys, placeholders, fallback, Australian and Chinese formatting, untranslated controls and import errors alongside the proxy and stream tests.
- `make browser-smoke` exercises English-first rendering with a Chinese browser locale, keyboard navigation, form errors, six viewport widths, chat drafts, citation focus and history. The reader fixtures provide deterministic source locations.
- `make i18n-check` exercises the actual API, worker, Chrome and both local models. Only the first upload is delayed by Playwright. The server handles the original bytes and both streamed answers. See the [local guide](LOCAL_GUIDE.md#language-and-answer-preferences) for prerequisites and screenshot paths.
