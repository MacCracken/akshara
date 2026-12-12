# Architecture notes

Non-obvious constraints, quirks, and invariants that a reader cannot derive from the code alone. Numbered chronologically — never renumber.

Not decisions (those live in [`../adr/`](../adr/)) and not guides (those live in [`../guides/`](../guides/)). An item here describes *how the world is*, not *what we chose* or *how to do something*.

## Items

- [001 — bpe_learn's pair counts are incremental, and only the live region is meaningful](001-bpe-pair-counts.md) (1.1.2)
- [002 — bpe_learn's argmax reads a row cache that is revalidated after each pass](002-bpe-argmax-row-cache.md) (1.2.0)
- [003 — tok_encode merges by rank for short inputs, and falls back to the passes](003-rank-ordered-encoder.md) (1.3.0)
- [004 — The GPT-2 encoder: pieces by hand, merges by heap, and why its ids are GPT-2's](004-gpt2-pretrained-vocabulary.md) (unreleased)
