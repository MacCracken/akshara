# 0003 — SmolLM2-style tokenizers: a digit split, and vocabularies with missing byte tokens

**Status**: Accepted
**Date**: 2026-12-15

## Context

anukulana imports llama-architecture models (its 1.8.x), and its fidelity checkpoint is
SmolLM2-135M ([the request](../development/issues/2026-12-15-anukulana-smollm2-tokenizer.md)).
SmolLM2's tokenizer ships GPT-2-format `vocab.json` and `merges.txt`, so
`gpt2_tok_load` almost takes it, but it differs from GPT-2's in two ways:

- **Its pre-tokenizer splits digits first.** `tokenizer.json` reads
  `Sequence [Digits { individual_digits: true }, ByteLevel { use_regex: true,
  add_prefix_space: false }]`: every numeric character is a piece of its own, and GPT-2's
  pattern runs within the runs between them. GPT-2 joins " 123" into one piece; SmolLM2
  gives " ", "1", "2", "3".
- **Its vocabulary has no single-byte token for 21 bytes** (0x04 0x06 0x13 0x14 0x16 0x1d,
  0xc0 0xc1, 0xf1 0xf2, 0xf5..0xff). Its BPE has no `unk_token` and no byte fallback, so HF
  tokenizers drops such a byte before the merges. `gpt2_tok_load` refuses the vocabulary
  (-4).

The 1.x surface is frozen (ADR 0001), and anukulana's GPT-2 path relies on
`gpt2_tok_load`'s refusal and `gpt2_tok_encode`'s pieces.

## Decision

**Two additive entries in the GPT-2 profile; the existing ones are unchanged.**

- `gpt2_tok_encode_digits`: the digit split, then `gpt2_tok_encode`'s loop over each piece
  as a text of its own (its pieces never cross a cut, and its pattern's lookahead sees the
  cut as the end of the text). Numeric is GPT-2's own class, Unicode Nd, Nl and No, which
  is Rust's `char::is_numeric`, the test HF's `Digits` makes.
- `gpt2_tok_load_partial`: a byte with no token loads as id -1, and every encode entry skips
  such a byte before the merges, HF's behaviour. `gpt2_tok_load` stays strict.
- **One span encoder** runs under both encode entries, so the merge loop is shared and
  `gpt2_tok_encode` runs exactly the loop it ran before.

## Consequences

- **Positive:** SmolLM2's tokenizer runs on akshara: 2,077 cases whose pieces and ids come
  from a reference of its definition, which HF tokenizers matches on all 2,058 valid-UTF-8
  ones (`tests/fixtures/smollm2_v1.bin`).
- **Positive:** nothing GPT-2 does changes. Its 2,059-case oracle, the main bundle
  (byte-identical) and the encode bench (unchanged within noise) say so.
- **Negative:** with a partial vocabulary, encode is lossy for the missing bytes: a text that
  holds one does not decode back to itself. That is the model's own tokenizer's behaviour,
  and the reason the strict loader stays the default.
- **Neutral:** other pre-tokenizer variants (Qwen's, llama 3's tiktoken pattern) would be
  further entries, each with its own oracle.

## Alternatives considered

- **A load-time flag that switches `gpt2_tok_encode`'s pre-tokenizer.** Rejected: an encode
  entry whose pieces depend on hidden state is harder to read and test than a named entry.
- **The digit split in anukulana, before calling `gpt2_tok_encode` per piece.** Rejected:
  pre-tokenization is the tokenizer's; anukulana's charter says the tokenizer is akshara's.
- **Map a missing byte to `<|endoftext|>` or another stand-in.** Rejected: HF drops it, and
  the ids must be the model's.
