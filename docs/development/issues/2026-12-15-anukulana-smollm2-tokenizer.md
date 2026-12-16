# anukulana needs SmolLM2's tokenizer: a digit-splitting pre-tokenizer, and a vocabulary with missing byte tokens

**Status:** 🟢 **RESOLVED in 1.3.3 (2026-12-15).** `gpt2_tok_encode_digits` and
`gpt2_tok_load_partial` ([ADR 0003](../../adr/0003-smollm2-style-tokenizers.md)); see
*Resolution*.
**Filed:** 2026-12-15, from anukulana's roadmap 1.8.x, bite 1.8.h (text in, text out for llama).
The same issue is filed in anukulana as `docs/development/issues/2026-12-15-akshara-smollm2-tokenizer.md`.
**Severity:** Medium for anukulana: its llama text path waits on it. None for akshara's existing
consumers.

## Summary

anukulana imports llama-architecture models and gates them on SmolLM2-135M
(`HuggingFaceTB/SmolLM2-135M`, revision `93efa2f`, Apache-2.0). Its tokenizer ships GPT-2-format
`vocab.json` (49,152 tokens) and `merges.txt` (48,900 merges), but `gpt2_tok_*` cannot run it:

1. **The pre-tokenizer differs.** `tokenizer.json` reads `Sequence [Digits { individual_digits:
   true }, ByteLevel { use_regex: true, add_prefix_space: false }]`, with no normalizer and no
   post-processor. Every numeric character is its own piece before GPT-2's pattern runs.
2. **21 bytes have no single-byte token**, so `gpt2_tok_load` returns -4. HF's BPE, with no
   `unk_token` and no byte fallback, drops such a byte before the merges.

## Resolution

- `gpt2_tok_encode_digits`: the digit split (Unicode Nd/Nl/No, Rust's `char::is_numeric`), then
  GPT-2's pattern within each run.
- `gpt2_tok_load_partial`: a missing byte loads as -1 and every encode entry drops it, HF's way.
- **Oracle:** `tests/fixtures/smollm2_v1.bin` (`tests/oracle/gen_smollm2_fixture.py`), 2,077
  cases; HF tokenizers agrees with the reference on all 2,058 valid-UTF-8 ones, and akshara
  matches every case's pieces and ids. Mutants: skipping the digit split, and keeping a missing
  byte, each fail the ids.
- **anukulana's side:** declare `tag = "1.3.3"`, load SmolLM2 with `gpt2_tok_load_partial`
  (its `tokenizer.json`), and encode with `gpt2_tok_encode_digits`.
- **A transformers finding on the way:** transformers 5.27.1's `AutoTokenizer` loads SmolLM2's
  tokenizer as a `GPT2Tokenizer` whose pre-tokenizer is a bare ByteLevel, dropping the `Digits`
  step its `tokenizer.json` declares, so its ids differ from HF tokenizers' (and the model's
  training tokenizer) wherever an indent or a run of spaces meets a digit. The oracle here comes
  from HF tokenizers on `tokenizer.json`, not from transformers.
