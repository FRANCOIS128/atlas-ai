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
