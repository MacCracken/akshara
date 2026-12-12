# akshara — Roadmap

> Remaining work only; shipped work is in [`CHANGELOG.md`](../../CHANGELOG.md),
> current state in [`state.md`](state.md).
>
> **1.x** takes only changes that keep every output on a valid input
> bit-identical ([ADR 0001](../adr/0001-optimizations-preserve-tokenizer-output.md))
> and every frozen signature ([`docs/api.md`](../api.md)) intact. Each item's gate
> is the suite's golden digests and 1.1.1 oracle, the fuzz harness, the aarch64
> CI job, and before/after rows in `bench-history.csv`. Anything that needs more
> than that is in the **2.0.0 backlog**.

## 1.x.x — standing work

- **Toolchain and dependency realigns** as patch releases whenever the cyrius
  pin moves. The pin, `lib/` (`cyrius lib sync --full`) and `cyrius.lock`
  (regenerated from scratch) change in one commit.
- **CI action pins.** Keep third-party actions on their current releases,
  pinned by commit SHA (the tag's `^{}` commit from `git ls-remote`). akshara
  moved softprops/action-gh-release to v3.0.4 ahead of rosnet and tyche, which
  still pin v3.0.3, and they follow when they are next touched.

## Next 1.x minor — a pretrained GPT-2 vocabulary (additive)

Closes [the anukulana request](issues/2026-11-09-anukulana-gpt2-pretrained-vocabulary.md):
load GPT-2's 50,257-token byte-level BPE and encode / decode with it, ids identical to
HF's GPT-2 tokenizer. **Additive under ADR 0001**: a new module with its own state and
`gpt2_tok_*` names; no frozen signature, constant, `g_*` global or existing output changes.
Planned 2026-12-12; **all seven bites landed the same day** (`CHANGELOG.md` `[Unreleased]`); the
version number is the operator's to name. The section stays until the cut moves it to the CHANGELOG.

**Decisions** (recorded in ADR 0002 and architecture 004 as they land):

- **A separate bundle profile.** `src/gpt2.cyr` builds into `dist/akshara-gpt2.cyr`
  (`[lib.gpt2]`, the rosnet GPU-profile pattern). It needs the stdlib `unicode` leaf
  (Unicode 17.0 general categories), which would add ~300 KB of string data to every
  bundle; attn11, tarka, tentib and prajna keep the default bundle unchanged.
- **Input is what callers already hold.** Token strings in GPT-2's printable byte mapping,
  indexed by id (HF `vocab.json` in id order, or GGUF `tokenizer.ggml.tokens`), and merge
  lines `"left right"` in rank order (`merges.txt` without its `#version` line, or GGUF
  `tokenizer.ggml.merges`), each as a (pointer, length) pair. The loader copies what it keeps.
- **Validation before install.** Every token decodes through the byte map; no two ids share
  bytes; all 256 single bytes are tokens; every merge's parts and result are tokens; no pair
  repeats; every merge is well-founded (uses only bytes and earlier merges' results). GPT-2's
  table passes all of it (checked 2026-12-12: 50,000 merges, merge r makes id 256 + r).
- **Stage, then commit.** Two reusable table slots: a load builds into the idle one and flips
  only on success, so a refused load leaves the installed table intact, and repeated loads
  stay inside twice the high-water mark (the bump allocator has no free).
- **The encoder is OpenAI's `encoder.py`, made O(n log n).** Pieces from GPT-2's
  pre-tokenizer pattern, scanned by hand; each piece merged lowest-rank-first with a heap,
  ties to the leftmost position. On a well-founded table this equals `encoder.py`'s
  all-occurrences-per-round loop (a merge only creates pairs of higher rank). Caller-provided
  scratch (`gpt2_tok_scratch_bytes(len)`), so encode allocates nothing.
- **Character classes.** `\p{L}` / `\p{N}` from the stdlib's Unicode 17.0 categories; `\s`
  is the White_Space property (25 code points, identical to HF's regex engine, probed over
  every scalar). The only differences from HF tokenizers 0.23.3 are 4,657 code points new in
  Unicode 17.0, which HF's older tables class as "other".
- **Bytes that are not UTF-8** are one "other" character each, as Python's `surrogateescape`
  gives `encoder.py`; HF cannot take them, so their oracle is `encoder.py` alone.
- **No special tokens are parsed from text** (tiktoken's `encode_ordinary`); a caller finds
  `<|endoftext|>` with `gpt2_tok_id` and appends it.

**Bites** (each ends with the full suite, golden digests unchanged, lint/fmt/doc clean):

| Bite | Content | Gate |
|---|---|---|
| G1 | `[lib.gpt2]` profile, `src/gpt2.cyr` with the byte map and caps, `tests/gpt2.tcyr` | the map equals `bytes_to_unicode`, both directions |
| G2 | `gpt2_tok_load` + `gpt2_tok_vocab` / `_nmerges` / `_id`, two-slot staging | every error code on a synthetic table; a refusal keeps the live table; repeated loads do not grow memory |
| G3 | the pre-tokenizer scanner | hand cases for every alternative of the pattern, invalid UTF-8, multi-byte whitespace |
| G4 | the heap encoder + `gpt2_tok_encode` / `gpt2_tok_scratch_bytes` | equals a verbatim `encoder.py` loop kept in the tests, on seeded random text |
| G5 | `gpt2_tok_decode` | round trip of every encoded case; refusals write nothing |
| G6 | the oracle fixture (`tests/oracle/gen_gpt2_fixture.py`, a disposable venv) and its gate; aarch64 CI step | every fixture case's pieces and ids equal HF's (= tiktoken = `encoder.py`) |
| G7 | benchmark row, `docs/api.md`, ADR 0002, architecture 004, CHANGELOG, state, the issue closed | CI's gates run locally; `cyrius distlib` regenerated |

## 2.0.0 backlog — needs a semantics or surface change

- **Remove the per-merge O(n) pass.** At the 64 MiB loader cap with K = 512,
  `bpe_learn` takes 45.7 s and the corpus rebuild 31.5 s, because each merge
  rewrites the whole store. A per-pair position index removes that pass but
  costs several bytes per token (gigabytes at the cap), breaking the
  fixed-allocation budget consumers size for. The rebuild half already exists
  for short inputs: 1.3.0's rank-ordered encoder
  ([architecture 003](../architecture/003-rank-ordered-encoder.md)) is
  O(n + K). Running it on the corpus needs its 12 bytes of scratch per byte
  (768 MiB at the cap) instead of the fixed `ENC_MAX` block.
- **`stream_tok` returns an error instead of exiting.** It exits on a bad
  index, a failed seek, a short read or (since 1.3.1) an id outside the
  vocabulary, because its callers (the training samplers) have no error path
  today; changing that changes their contract.
- **A tokenizer handle instead of process-global `g_*` state.** Today one corpus
  and one tokenizer exist per process, and consumers read and write the globals
  directly and serialize them into checkpoints.
- **Larger caps.** `BPE_MAX_MERGES` 512, `BPE_VMAX` 768 and `BPE_MAX_TOKLEN` 64
  are frozen constants that consumers size fixed buffers from (attn11's
  checkpoint loader keeps a 768-slot stack table) and that checkpoints and
  shards encode.
- **Tokenization semantics.** Any change to merge selection, pair counting or
  encode order, plus pre-tokenization (word splitting), Unicode normalization
  and special tokens. Each changes which ids a text encodes to, and so
  invalidates every trained checkpoint.
