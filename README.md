# Atlas AI

Atlas AI is a planned multi-document assistant for people who need to check an answer against the original text. Support engineers could compare product manuals, and students could trace an explanation back to lecture notes. The goal is to accept questions in English or Chinese and use retrieval-augmented generation (RAG) to connect every key claim to a source passage.

**Status:** Planning only. This repository defines the product, roadmap and delivery rules. Phase 1 has not started. There is no runnable API, model pipeline or demo yet.

## First user story

A support engineer uploads two English manuals and asks in Chinese how long the product can work offline and what happens when it reconnects. If the limits differ by version, the answer should give both limits and cite the exact paragraph in each manual. If neither manual covers reconnection, the answer should say that the manuals leave that question open.

The first local API will return paragraph references that can be checked against the input. Later phases will add PDF page references, clickable citations, shared workspaces and access controls.

## Design direction

Start with a modular monolith using Python, FastAPI, PostgreSQL and pgvector. Keep a low-cost local path for the full question-to-answer flow without requiring a paid API. Choose models, retrieval methods and optional visual processing based on measured quality, latency and cost.

Use only original, shareable demo materials. Treat document text as evidence, never as instructions. Until workspace isolation passes verification, demos are limited to one user on the local machine.

## Project guide

- [Roadmap](docs/ROADMAP.md) — scope and acceptance criteria for all eight phases.
- [Phase 1 tasks](TASKS.md) — seven ordered units, starting with the local API.
- [Development rules](AGENTS.md) — authorization, testing and Git workflow.
