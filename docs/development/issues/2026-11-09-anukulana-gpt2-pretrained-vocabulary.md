# Request: load a pretrained byte-level BPE (GPT-2's 50,257-token vocabulary), so anukulana can run text in, text out

**Status:** ✅ **RESOLVED** in akshara 1.3.2 (2026-12-12): `src/gpt2.cyr`, bundled as
`dist/akshara-gpt2.cyr`. The suggested acceptance is met: ids equal HF's GPT-2 tokenizer (and tiktoken and
`encoder.py`) on a committed 2,059-case fixture covering contractions, digit runs, Unicode letters,
white-space runs and bytes that are not UTF-8. Names: `gpt2_tok_load` / `gpt2_tok_encode` /
`gpt2_tok_decode` ([`docs/api.md`](../../api.md)).

**For anukulana's side** (found while building this): the staged `~/models/gpt2/*.gguf` files carry
**no `tokenizer.*` metadata** at all (only `general.architecture`), so the GGUF route needs a GGUF
converted with its tokenizer (llama.cpp's converter writes `tokenizer.ggml.tokens` / `.merges`), or the
HF route: `vocab.json` + `merges.txt` at the pinned revision. Import `dist/akshara-gpt2.cyr` alone and
declare the stdlib `unicode` leaf; `<|endoftext|>` is not parsed from text — append
`gpt2_tok_id("<|endoftext|>", 13)` (50256) yourself.

**Consumer side done (2026-12-12):** anukulana 1.6.2 wires akshara 1.3.2's GPT-2 profile and
adds `gpt2-text`, a prompt → greedy continuation. Its `make text-gate` reproduces HF transformers'
greedy continuations of four prompts id for id, through both the safetensors and GGUF doors.

**Placement:** 1.3.2. As new, separate functions it is additive under ADR 0001: no existing output
changes.
**Discovered:** 2026-11-09, by anukulana's roadmap review. anukulana's roadmap said "wire akshara (the
GPT-2 BPE)", but akshara 1.3.1 cannot load a pretrained vocabulary.
**Severity:** None for akshara's current consumers. It blocks anukulana's "text in, text out" item. It
also blocks a real drift measure for quantized models: today anukulana can only feed integer token
patterns, whose top-2 logit margins are near ties.
**Affects:** akshara 1.3.1.

## Summary

anukulana imports and runs a pretrained GPT-2 (HF safetensors, or a llama.cpp GGUF). To take a text
prompt and print a greedy continuation, it needs that model's own tokenizer, reproduced exactly. What
akshara has today is a different thing:

| | akshara 1.3.1 | GPT-2's tokenizer |
|---|---|---|
| Vocabulary | learned from a corpus: the bytes that occur, then up to 512 merges (`bpe_learn`) | fixed: 256 byte tokens, 50,000 ranked merges and `<\|endoftext\|>` (50,257 ids) |
| Ids | learn order | the pretrained `vocab.json` order |
| Before merging | none | a pre-tokenizer splits the text, and merges never cross its pieces |
| Byte handling | raw bytes | each byte mapped to a printable code point (`bytes_to_unicode`) before merging |
| State | process-global `g_*` | — |

GPT-2's pre-tokenizer is the pattern
`'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+`.
The stdlib already classifies code points (`unicode_category`, `lib/unicode/categories.cyr`), which
covers `\p{L}` and `\p{N}`.

**Where the vocabulary comes from.**

- **HF:** `vocab.json` and `merges.txt` beside the checkpoint. anukulana pins
  `openai-community/gpt2` at revision `607a30d783dfa663caf39e06633721c8d4cfcd7e`.
- **GGUF:** a llama.cpp GGUF carries the same data as metadata: `tokenizer.ggml.model = "gpt2"`,
  `tokenizer.ggml.tokens` (string[50,257]), `tokenizer.ggml.merges` (string[50,000]) and
  `tokenizer.ggml.eos_token_id`.

anukulana's GGUF parser already reads metadata arrays, so it could hand akshara either form.

## Ask

An additive pretrained-vocabulary mode. A sketch; the names are akshara's to choose:

1. **Install a ranked merge table and its token strings** from caller memory, e.g.
   `bpe_load_ranked(tokens, n_tokens, merges, n_merges)`. Validate them: ranks unique, every merge's
   result in the vocabulary, sizes bounded. It must not touch the corpus-learned state, or must be
   clearly a separate mode.
2. **Encode with GPT-2's pre-tokenizer and byte mapping**, returning the pretrained ids, e.g.
   `tok_encode_bpe_pretrained(text, len, out)`.
3. **Decode** ids back to bytes.

**Suggested acceptance:** ids bit-identical to HF's GPT-2 tokenizer on a committed fixture of strings.
The fixture would be generated once in a disposable venv, as akshara's oracle and anukulana's
`gen_fixture.py` are. It should cover contractions, digit runs, Unicode letters, whitespace runs
(the `\s+(?!\S)` rule), and bytes that aren't valid UTF-8.

A tokenizer handle instead of global state (akshara's 2.0 backlog) would be nicer, but anukulana's
CLI holds one model per process, so a global install works for it.

anukulana's side, once this lands: a prompt → greedy-continuation command. It stays greedy; the
sampler zoo belongs to the Type-2 reference, per rupantara's scope.
