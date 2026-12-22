# Project status

Milestone 1 on feat/level1-investigation-engine covers the CLI, shared models, local SQLite producer, bounded investigation, evidence timeline, SQL verification and JSON/Markdown reports. The numbered ROADMAP.md phases remain a planning reference.

Verified offline with Python 3.12. Provider contract tests use mocked responses. Two live runs with IA_MODEL=gemini-3.1-flash-lite completed without fallback (three model calls, 294 tokens per run). The default 3.8 model returned server errors during testing. Verify organizer integration requirements.

Remaining Level 1 work includes additional failure classes, unfamiliar incident evaluation, broader masking and connector hardening, usage declaration and presentation. Level 2 remains deferred.
