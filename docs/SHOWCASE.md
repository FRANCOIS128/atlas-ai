# Isolated recorder demo

Use Docker Desktop, the [local prerequisites](STARTUP.md) and both pinned Ollama models on loopback. Only a trusted local machine is supported. Keep the same project name, port offset and model port for later commands.

```sh
make setup
make showcase-check
```

Choose two different throwaway passwords of 12 to 256 characters at the hidden prompts. The script provisions `demo-owner` and `demo-reader` through the normal operator path on the first run. Use the same passwords next time. No password defaults, external identity provider or outgoing mail are involved.

The script creates a dedicated Compose project, waits for migrations and service probes, signs in through the web proxy and creates **Recorder lab** with a **Library** collection. It imports two original Markdown files as independent editions so a single comparison can see both. Celery indexes the documents with the local embedding model. A stored owner conversation named **Replay across editions** contains the comparison and the unsupported question.

| Check | Expected observation |
| --- | --- |
| 请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。 | [R1](../examples/finch-r1.md) gives 20 seconds, [R2](../examples/finch-r2.md) gives 47. Click each marker and compare line 5 with the English source. |
| Finch Recorder 的退款期限是多少天？ | Insufficient evidence with no citations. |
| Reader access | The viewer can load both original passages. The server rejects collection creation with HTTP 403. Private owner conversations stay private. |
| Restart | The existing sessions, document IDs, answers, source text and read-only access survive the stack restart. |

Open [the demo reader](http://127.0.0.1:33177) and sign in as `demo-owner`. Select **历史对话** to inspect the saved questions. Use **新建对话** to try a fresh request. Sign out before using the viewer account, or use a separate browser context.

`make showcase` prepares the same library without the restart check. Repeating either command reuses verified history and existing imports. It does not measure fresh inference when those answers already exist. Use a fresh name to start from an empty project. `make showcase-stop` stops only this demo and preserves its data.

## Isolation and cleanup

The default project is `atlas_demo_reader`. The web, API, PostgreSQL, Redis and MinIO ports are 33177, 38177, 55877, 16477 and 19177 respectively. All published ports use loopback. To run a separate demo, export `ATLAS_DEMO_NAME=second` and `ATLAS_DEMO_OFFSET=30` before the commands. The example adds 30 to each port. The host model service remains on `ATLAS_OLLAMA_PORT`. Use a name starting with a lowercase letter followed by 1 to 20 lowercase letters, digits or underscores. Choose an offset from 0 through 1000.

The launcher ignores general project and database overrides, restricts Docker to a local context, and labels demo resources with a checkout-specific identifier. It refuses unrecognized resources, copied or modified markers and port collisions. Keep the ignored checkout marker and local MinIO configuration. A forgotten password or missing marker calls for a fresh name. Avoid reusing a demo project for personal documents.

No command here deletes volumes. For disposable cleanup, first stop the demo and inspect the exact Compose project and its `org.atlas.demo` labels. Only remove resources after independently confirming they belong to that disposable demo and their contents may be discarded. Never prune shared Docker storage or clear the whole project cache.
