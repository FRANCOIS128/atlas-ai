# Phase 1 — Minimal local RAG

**Status:** 6 of 7 units complete.

Work in order, one independently verified unit at a time. Follow [AGENTS.md](AGENTS.md) and the [roadmap](docs/ROADMAP.md). Each unit includes its own tests and any documentation needed to repeat them.

- [x] **1. API** — Start FastAPI on loopback. Verify startup and a health request without requiring a database or model.
- [x] **2. Database** — Set up PostgreSQL and pgvector. Apply the schema to an empty database and test persistence and retrieval of document and passage records.
- [x] **3. Chunking** — Ingest plain text and Markdown. Test paragraph boundaries, stable source references, empty input and long passages. Check that each chunk maps back to the original text.
- [x] **4. Vector retrieval** — Generate real local embeddings, store them in pgvector and retrieve ranked passages. Verify that Chinese and English queries find the expected English paragraph in a small corpus.
- [x] **5. Cited answers** — Generate answers from retrieved evidence. Check each claim against its cited paragraph, preserve both sides of version conflicts and state evidence gaps. Test that instructions inside documents are treated as data.
- [x] **6. End-to-end verification** — Run the local API from a clean database with multiple original English manuals and real models. Demonstrate bilingual questions, traceable citations, conflicting versions and an unsupported question without paid services.
- [ ] **7. CI and reproducibility** — Run repeatable baseline checks in CI. Verify the local setup and demo instructions from a fresh checkout. Clearly identify which checks use real models and which use test doubles. Full-stack delivery belongs to Phase 7.
