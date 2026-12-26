# Public reader design

## Scope

The personal portfolio demo branches from the English-first reader at `ab1d2f4`, which includes main at `2ef2758`. Build a separate, read-only application in `demo/`. Deploy an explicit list of files to a new Hobby project with no Git auto-deploys. Never send the checkout, local environment or Docker contexts to the host.

The full reader authenticates through a loopback Next.js proxy. FastAPI checks workspace membership and document grants before pgvector retrieval. Celery, Redis, MinIO and Ollama index private versions and preserve personal history. None of those services, credentials, cookies, addresses or routes belong in the public deployment. Leave the proxy's host, origin and CSRF guards intact.

## Decision

- Serve static assets and a single Node function on the same Vercel origin. Keep only the current tab's conversation in memory. Send one question at a time. No account, history API, uploads, tools or arbitrary URLs.
- Compile a small allowlist of original Markdown into an immutable, line-addressed corpus. Include both Finch editions as separate sources and Heron as a control. Exclude the unversioned Finch duplicate, holdout data and private collections.
- Use a bilingual sparse index with deterministic top five results. At this scale the entire public index fits in the function. This avoids a database, embedding service and new external credentials. The local Dense benchmark does not describe this path.
- Run Qwen2.5 0.5B Instruct (Apache 2.0, Q4_0) inside the function with llama.cpp. Fetch the [fixed GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) on cold start, verify SHA-256 and reuse only the weights. The model host receives a fixed file request. Questions stay in the function, with a new context per passage.
- Stream progress and release only a checked final result. Bind generated claims to retrieved passage IDs and exact text. Calculate differences from cited measurements. Distinguish missing evidence from rejected output, infrastructure failures and throttling.
- Coordinate short visitor limits, concurrent leases and a daily attempt counter with conditional writes to one private Blob. Retain no questions, replies or raw addresses in the ledger. Fail closed if enforcement is unavailable.

## Constraints and acceptance

This is a personal, non-commercial [Hobby](https://vercel.com/docs/plans/hobby) project. Keep well below [Blob's included operations](https://vercel.com/docs/vercel-blob/usage-and-pricing). Budget for contention and cold starts. A zero-priced Gateway request returned HTTP 403 requiring a payment method. No card was added. The [Gateway free tier](https://vercel.com/docs/ai-gateway/pricing) has per-model limits. Monthly credit is not permission to buy credits. Recheck the plan, model, pricing, [identity](https://vercel.com/docs/ai-gateway/authentication-and-byok) and [conditional write semantics](https://vercel.com/docs/vercel-blob/using-blob-sdk) before changing providers.

Verify retrieval, unsupported questions, source integrity, malformed output and quota races offline. Then exercise an anonymous production browser in English and Chinese, compare both line 5 values, inspect a new paraphrase, open the highlights, test refusal, clear, isolation, mobile layout and a real limit. Review network errors and deployment logs before advertising any URL. Keep the previous production deployment available for rollback.

## Admission and privacy

Only same-origin JSON POSTs to `/api/ask` are supported. Send one `question` of at most 320 UTF-16 units in a body of at most 2,048 bytes. The private ledger uses origin reads and ETag-conditional writes. A random HMAC key rotates after the one-minute window goes idle. The server trusts only the Vercel edge address header. Shared addresses share a limit. The application stores no chat history. Infrastructure providers may process request metadata.

Four attempts per rolling minute per address, 24 admitted questions per UTC day across all visitors and two concurrent leases include failures and evidence gaps. One question uses at most three serial generations of 76 tokens each, hence at most 72 generations per daily allocation. A 65-second inference deadline is shorter than the 95-second lease. Failed release delays reuse until expiry. A failed reservation cannot reach inference. There is no paid failover.

## Production path

[Open the live reader](https://atlas-ai-reader.vercel.app/). The production alias points at the independent `atlas-ai-reader` project. It does not track a Git branch. A pull request or merge cannot update this deployment.

```mermaid
flowchart LR
    Tab[Anonymous browser] -->|One question| Fn[Vercel Node function]
    Fn -->|Reserve and release| Budget[(Private Blob)]
    Fn --> Rank[BM25 over eight source lines]
    Rank --> Model[Qwen2.5 on CPU]
    Model --> Check[Check quantities and references]
    Check -->|Progress then final result| Tab
    Tab -->|Match immutable ID| Source[Highlighted English passage]
```

`compile.mjs` takes a fixed file list. The title and heading provide context. Each text line receives a truncated SHA-256 file fingerprint and original line number. The browser and function receive the same rows. Search uses BM25 with k1 1.2, b 0.75, a small bilingual vocabulary, product scoping and a maximum of five candidates. No embeddings or external vector service run here. An unqualified edition comparison targets Finch. Only selected passages reach the model. There is no account, conversational memory, document upload or general web search.

The function sends newline-delimited JSON events. A search emits `retrieval`, optionally `generation`, then `complete` with an answer or evidence status. A service failure can end in `error`. The client waits for completion and never streams unchecked draft tokens. Each generation is bound to one passage before decoding. The application checks numbers, edition identifiers and selected terms and computes a difference only for comparable units. Clicking a citation marks the actual source line. These checks cannot establish full semantic entailment. A model can still make mistakes. The tiny vocabulary can also miss a relevant passage.

## Test the reader

Run from the repository root with Node 22, Python 3, Chrome and the existing locked reader dependencies. The offline tests use no model, public quota or Vercel credentials.

```sh
make web-setup
npm ci --prefix demo --ignore-scripts --omit=optional --no-audit --no-fund
npm test --prefix demo
python3 -m http.server 34188 --bind 127.0.0.1 --directory demo/public
```

In a second terminal run `node demo/test/browser.mjs`. Stop the fixture server with Ctrl+C. It serves the UI only. Playwright intercepts inference and exercises both desktop and mobile views.

To repeat production acceptance, wait for a quiet minute and run `node demo/test/live.mjs --live` from the root after indexing. This submits four questions and expects the fifth request to receive HTTP 429. Other visitors on the same network, a full ledger or a slow model can change the result. Screenshots go under `demo/.cache/captures/`. The test never resets public limits.

## Verified browser run

The [deployed revision](https://github.com/FRANCOIS128/atlas-ai/commit/38d8fde0756def46944550c629536f2e8c8151e6) produced the following observations on the stable HTTPS alias. The test used two fresh Chrome contexts at 1440 × 900 and 390 × 844. Times include browser, network and admission overhead. The measured generation stage includes model setup when needed. Each row represents one observation, with no percentile or uptime claim.

| Question or action | Evidence | Browser elapsed |
| --- | --- | ---: |
| Which version has a longer replay buffer, and by how much? | R1 20 s, R2 47 s, difference 27 s. Both line 5 highlights matched. | 12.308 s |
| 我刚按下回放，R2 能保留前几秒的视频？ | 47 s, R2 line 5, mobile return to chat | 2.050 s |
| If I take the current clip off a Heron recorder, what format will it export? | WebM, Heron line 9 | 2.183 s |
| What is the refund policy for Finch Recorder? | Insufficient evidence, no citation or generation | 0.593 s |
| Fifth request within one minute | HTTP 429, visible limit message | 0.393 s |

The first production build rejected the Chinese paraphrase because a draft omitted the quantity. The revised prompt carries the retrieved duration through in digits. The same test then passed. Separate free-form English and Chinese comparisons took 11.331 s and 3.676 s. Each returned both sources and the 27-second difference. Clearing one context left the other untouched. There were no unexpected browser errors or unfinished requests. Intentional probes returned 404 for the local-only endpoints and 405 for a GET on the question route. Model quality beyond these examples remains unmeasured.

| [Mobile question](images/demo-mobile.png) | [Mobile citation](images/demo-mobile-source.png) |
| --- | --- |
| ![Chinese answer in an anonymous tab](images/demo-mobile.png) | ![Exact English source on a phone](images/demo-mobile-source.png) |

## Operator notes

Vercel provisions the following environment automatically for an OIDC-connected private store. Never copy identity tokens into files. No application API key is needed.

```dotenv
# Example identifiers only
BLOB_STORE_ID=store_example
# Optional verified local GGUF path for a separate Node development process
ATLAS_MODEL_PATH=/path/to/qwen2.5-0.5b-instruct-q4_0.gguf
```

Leave `ATLAS_MODEL_PATH` unset in production. The function downloads a pinned 428,730,208-byte file into temporary storage on a cold instance and verifies it using [the digest in the loader](../demo/lib/model.mjs). A cold download or provider outage can delay or prevent inference. No question goes to the file host. The [Hobby limits](https://vercel.com/docs/plans/hobby) include 4 active CPU hours and 360 GB-hours of provisioned memory per month. [Blob limits](https://vercel.com/docs/vercel-blob/usage-and-pricing) include 2,000 advanced operations. Two successful writes per question would use 1,488 operations over 31 fully booked days, excluding contention and administration. Rejected attempts can still consume reads. Account allowances can be shared and exhausted before the application limit. No paid inference, overage purchase or automatic upgrade is configured.

For an authorised update, verify the target account and free plan, the existing OIDC store connection and the staged paths. Run the offline tests first. The build below requires the operator's authenticated Vercel CLI. It packages just 16 reviewed files and pins the Linux CPU backend. Use the existing project only.

```sh
out=$(node demo/stage.mjs)
(cd "$out" && vercel deploy --project atlas-ai-reader --prod --dry)
# After reviewing the manifest
(cd "$out" && vercel deploy --project atlas-ai-reader --prod --yes)
```

Check the production alias and function logs, then rerun the anonymous test with sufficient quota. Monitor the project's CPU, memory and Blob usage in Vercel. For rollback, select a previously verified production deployment in this project's dashboard, check its ID and run `vercel rollback DEPLOYMENT_ID` in the linked project. Verify the alias and the citations again. Rollback preserves the private budget ledger. Do not lower the safety checks to recover service.
