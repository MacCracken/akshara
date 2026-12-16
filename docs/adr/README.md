# Architecture Decision Records

Decisions about akshara — what we chose, the context, and the consequences we accept. Use these when a future reader would reasonably ask *"why did we do it this way?"*

## Conventions

- **Filename**: `NNNN-kebab-case-title.md`, zero-padded to four digits. Never renumber.
- **One decision per ADR.** If a decision supersedes a prior one, add a new ADR and set the old one's status to `Superseded by NNNN`.
- **Status lifecycle**: `Proposed` → `Accepted` → (optionally) `Superseded` or `Deprecated`.
- Use [`template.md`](template.md) as the starting point.

## ADR vs. architecture note vs. guide

| Kind | Lives in | Answers |
|---|---|---|
| ADR | `docs/adr/` | *Why did we choose X over Y?* |
| Architecture note | `docs/architecture/` | *What non-obvious constraint is true about the code?* |
| Guide | `docs/guides/` | *How do I do X?* |

## Index

- [0001 — Optimizations preserve every tokenizer output bit for bit](0001-optimizations-preserve-tokenizer-output.md) — Accepted, 2026-11-09
- [0002 — A pretrained GPT-2 vocabulary, as an additive module with its own bundle](0002-pretrained-gpt2-vocabulary.md) — Accepted, 2026-12-12
- [0003 — SmolLM2-style tokenizers: a digit split, and vocabularies with missing byte tokens](0003-smollm2-style-tokenizers.md) — Accepted, 2026-12-15
