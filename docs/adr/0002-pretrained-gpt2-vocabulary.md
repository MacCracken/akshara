# 0002 — A pretrained GPT-2 vocabulary, as an additive module with its own bundle

**Status**: Accepted
**Date**: 2026-12-12

## Context

anukulana imports and runs a pretrained GPT-2, but can only feed it integer
patterns: akshara's BPE learns its own merges from a corpus (at most 512) and
cannot load GPT-2's 50,000
([the request](../development/issues/2026-11-09-anukulana-gpt2-pretrained-vocabulary.md)).
GPT-2's tokenizer differs from akshara's in every respect that ADR 0001 freezes:

- the id order is `vocab.json`'s;
- a pre-tokenizer splits the text, and merges never cross its pieces;
- each byte is spelled as a printable stand-in;
- merges are ranked, not learned.

The 1.x surface is frozen (`docs/api.md`), and four consumers (attn11, tarka,
tentib, prajna) build against the default bundle.

## Decision

GPT-2's vocabulary is a **new module, `src/gpt2.cyr`, with its own state and
`gpt2_tok_*` names**. It changes no frozen signature, constant, `g_*` global or
output. It builds into its own bundle profile, `dist/akshara-gpt2.cyr`
(`[lib.gpt2]`), which a consumer imports alone.

- **A separate profile.** The module needs the stdlib `unicode` leaf for
  `\p{L}` / `\p{N}`. That leaf brings all of `lib/unicode`, about 300 KB of string
  data. The default bundle's `.deps` stays `io` only, so the four existing
  consumers do not pay for it.
- **Input is what a checkpoint ships.** The loader takes token strings spelled in
  the stand-ins, indexed by id, and merge lines `"left right"` in rank order, each
  as a (pointer, length) pair. That is HF `vocab.json` in id order with
  `merges.txt`, or GGUF `tokenizer.ggml.tokens` / `tokenizer.ggml.merges`.
  akshara parses neither JSON nor GGUF; the consumer that reads the file hands
  over the strings. The loader copies what it keeps.
- **Validate everything, then commit.** The loader refuses:
  - a token outside the stand-ins (-2);
  - two ids with the same bytes (-3);
  - a byte without a single-byte token (-4);
  - a malformed merge line (-5);
  - a merge whose result is not a token, that repeats a pair, or that is not
    well-founded (-6).

  A load builds into the idle one of two reusable table slots and becomes live
  only on success, so a refusal leaves the installed table intact. Repeated loads
  stay within twice the high-water mark; the bump allocator has no free.
- **The encoder follows HF's merge order with a heap** (architecture 004). This
  equals OpenAI's `encoder.py` on GPT-2's table and is O(n log n) per piece. The
  caller provides scratch (`gpt2_tok_scratch_bytes`), so encoding allocates
  nothing.
- **Text is bytes.** A byte that is not UTF-8 is one "other" character, as
  `encoder.py` sees it under `surrogateescape`.
- **No special tokens are parsed from text.** This matches tiktoken's
  `encode_ordinary`; a caller finds `<|endoftext|>` with `gpt2_tok_id` and
  appends it.
- **The oracle is external and triangulated.** `tests/fixtures/gpt2_v1.bin`
  (1.45 MB) holds GPT-2's vocabulary and merges at the revision anukulana pins,
  plus 2,059 cases. `tests/oracle/gen_gpt2_fixture.py` writes it in a disposable
  venv and refuses to unless `encoder.py`, HF tokenizers and tiktoken agree on
  every case each can take. The suite matches every case's pieces and ids, and
  decodes each back to its text.

## Consequences

- **Positive**:
  - anukulana can tokenize real text for GPT-2 (text in, text out) and measure
    drift on real prompts.
  - Any GPT-2-scheme vocabulary loads through the same call.
  - Nothing an existing consumer persisted changes.
- **Negative**:
  - akshara now holds two tokenizers that share no code.
  - A 1.45 MB fixture is committed.
  - 4,657 code points new in Unicode 17.0 class differently from HF tokenizers
    0.23.3, whose regex tables predate them.
  - A table that HF accepts but that is not well-founded is refused.
- **Neutral**:
  - SentencePiece and tiktoken-style vocabularies (llama-class models) are a
    separate decision for anukulana's llama import.
  - The global, single-table state matches anukulana's one model per process; a
    tokenizer handle stays on the 2.0.0 backlog with tok.cyr's.

## Alternatives considered

- **Extend tok.cyr's BPE** with larger caps and a pre-tokenizer. Rejected: the
  caps, the `g_*` tables and the encode semantics are frozen, and consumers
  serialize them into checkpoints (roadmap, 2.0.0 backlog).
- **Ship it in the default bundle.** Rejected: it would add about 300 KB of
  Unicode data to attn11, tarka, tentib and prajna, which never call it.
- **A compact letter/number table inside akshara** instead of the stdlib leaf.
  Rejected for now: it would duplicate Unicode data cyrius maintains and drift
  from it at the next Unicode version.
- **`encoder.py`'s per-round loop.** Rejected as the encoder because it is O(n²)
  on a long piece. It is kept in the tests as the reference.
- **Parse `<|endoftext|>` in text, as HF does.** Rejected: a prompt that contains
  the string would silently become a control token. tiktoken makes the same
  choice by default.
