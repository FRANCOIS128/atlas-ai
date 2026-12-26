# Isolated recorder demo

Use Docker Desktop, the [local prerequisites](STARTUP.md) and both pinned Ollama models on loopback. Only a trusted local machine is supported. Keep the same project name, port offset and model port for later commands.

```sh
make setup
make showcase-check
```

Choose two different throwaway passwords of 12 to 256 characters at the hidden prompts. The script provisions `demo-owner` and `demo-reader` through the normal operator path on the first run. Use the same passwords next time. No password defaults, external identity provider or outgoing mail are involved.

The script creates a dedicated Compose project and waits for migrations and service checks. It signs in through the web proxy and imports the two English Markdown manuals into **Recorder lab** → **Library**. Celery indexes the editions as separate documents so one search can find both. The script submits the questions below through the conversation API and checks the saved responses.

## Open the two chats

Open the [demo reader](http://127.0.0.1:33177) and sign in as `demo-owner`. The first visit starts in English regardless of the browser language. The globe in the top right switches to **中文** or back to **English**, even before sign-in. The browser remembers this choice in a cookie for up to a year.

Use **Chat History** (历史对话) to open either conversation in **Library** (资料库). Switching languages leaves the saved titles, answers, citations and source text intact.

| Saved chat | Comparison | Unsupported question |
| --- | --- | --- |
| Finch replay comparison (English) | How many seconds of replay buffer do Finch Recorder R1 and R2 each save? | What is the refund policy for Finch Recorder? |
| Replay across editions | 请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。 | Finch Recorder 的退款期限是多少天？ |

For both comparisons, follow the citation beside each figure to **Source Viewer** (原文核对). Check the highlighted sentence on line 5 of [R1](../examples/finch-r1.md#L5) for **20 seconds** and [R2](../examples/finch-r2.md#L5) for **47 seconds**. The wording and order of citations can vary. Neither manual covers refunds. Both refund questions should show **Insufficient Evidence** (证据不足) without citations.

Sign in as `demo-reader` in a separate private window. The viewer can read both manuals and has a separate chat history. The script checks that the viewer can fetch the cited passages and receives HTTP 403 when creating a collection. After a restart it checks the same sessions, document IDs, answers, sources and viewer permissions again.

`make showcase` skips the restart check. Repeating either command reuses existing imports and verified turns, including the original Chinese chat on older installations. Use **New Chat** (新建对话) for a fresh request. If a demo title conflicts with unrelated history, choose a fresh project name below. `make showcase-stop` stops only this demo and preserves its data.

## Isolation and cleanup

The default project is `atlas_demo_reader`. The web, API, PostgreSQL, Redis and MinIO ports are 33177, 38177, 55877, 16477 and 19177 respectively. All published ports use loopback. To run a separate demo, export `ATLAS_DEMO_NAME=second` and `ATLAS_DEMO_OFFSET=30` before the commands. The example adds 30 to each port. The host model service remains on `ATLAS_OLLAMA_PORT`. Use a name starting with a lowercase letter followed by 1 to 20 lowercase letters, digits or underscores. Choose an offset from 0 through 1000.

The launcher ignores general project and database overrides, restricts Docker to a local context, and labels demo resources with a checkout-specific identifier. It refuses unrecognized resources, copied or modified markers and port collisions. Keep the ignored checkout marker and local MinIO configuration. A forgotten password or missing marker calls for a fresh name. Avoid reusing a demo project for personal documents.

No command here deletes volumes. For disposable cleanup, first stop the demo and inspect the exact Compose project and its `org.atlas.demo` labels. Only remove resources after independently confirming they belong to that disposable demo and their contents may be discarded. Never prune shared Docker storage or clear the whole project cache.
