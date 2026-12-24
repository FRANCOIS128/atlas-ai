# Local prerequisites and startup checks

Run commands from the repository root. Use a dedicated Compose project for experiments. The reference checkout uses macOS 26.7.3 on Apple silicon with 18 GiB RAM. This is the smallest machine verified here. Other platforms and smaller machines need separate validation.

| Component | Verified setup and lock |
| --- | --- |
| Python | 3.12.0 on the host, 3.12.16 in the worker, uv 0.14.0 with `uv.lock`. Only Python 3.12 is supported. |
| Reader | Host Node 20.16.0 with npm 10.8.1. The reader requires Node 20.9 or later. The container reference uses Node 22.24.0. Use `npm ci` with `web/package-lock.json`. |
| Services | Docker engine 27.5.1 and Compose 2.32.4 on Docker Desktop. The diagnostic requires Compose 2.24 or later. GNU Make 3.81 was used. |
| Data | PostgreSQL 16.12, pgvector 0.8.1, Alembic head 0012, Redis 7.4.12, private MinIO. See the image digests in `compose.yaml`. |
| Inference | Ollama 0.40.25 on loopback. See [the reference digests](../evaluation/freeze.json) for both Qwen3 tags. The live Phase 6 protocol also checks the exact host runtime. |

## Before first boot

Use the [model preparation instructions](../README.md#prepare-the-two-local-models) first. Keep the service bound to loopback. A container cannot reach the host at its own 127.0.0.1. Never expose the model server on all host interfaces.

Copy [.env.example](../.env.example) to an untracked `.env` only if needed. To apply overrides consistently across Compose, host commands and Next.js, export them in the shell. Always use the same overrides in each terminal. Keep passwords out of project files. The storage initializer creates a local credential file under the ignored cache. Keep it with the corresponding volumes.

```sh
make setup
make doctor
make db
make migrate
make doctor-running
```

Run migrations only on an empty local project or a library prepared for an upgrade. See [explicit ownership](ACCESS.md#upgrade-from-a-personal-library) before opening older data. Start API and reader processes after the checks. Stop the data services with `make stop`. Named volumes survive normal shutdown.

| Symptom | Resolution |
| --- | --- |
| uv missing | Install uv 0.14.0 on PATH or set `UV` to its executable. Install Python 3.12 if automatic interpreter downloads are unavailable. |
| Docker unavailable | Start the local engine. Check `docker version` and `docker compose version` before retrying. |
| Port conflict | Choose unused ports in the template. If this project's services already own the data ports, run `make doctor-running` with API and web stopped. |
| Disk pressure | Keep at least 5 GiB free on the checkout filesystem after provisioning models. Allow additional room for images, the Docker VM and uploads. Check Docker storage separately. |
| Ollama or model missing | Check the selected port and run `ollama list` against that server. Pull the two required tags explicitly. A changed digest invalidates the frozen live experiment. |
| Missing tables or schema drift | Confirm the project, ports and owner. Apply `make migrate`, then run `uv run --locked alembic check`. |
| Node or npm unavailable | The web container supplies both. Host builds, TypeScript tests and browser checks require a local installation. |

The checks do not pull models, stop processes, clear data or apply migrations. Port checks are point-in-time observations. A different process can still claim a port before launch.
