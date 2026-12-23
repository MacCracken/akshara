# akshara — Roadmap

> Open work only, in the order to do it. Shipped work is in
> [`CHANGELOG.md`](../../CHANGELOG.md), current state in [`state.md`](state.md).
>
> **1.x** takes only changes that keep every output on a valid input
> bit-identical ([ADR 0001](../adr/0001-optimizations-preserve-tokenizer-output.md))
> and every frozen signature ([`docs/api.md`](../api.md)) intact. Each item's gate
> is the suite's golden digests and 1.1.1 oracle, the fuzz harness, the aarch64
> CI job, and before/after rows in `bench-history.csv`. Anything that needs more
> than that is in the **2.0.0 backlog**.

To check a change, run `cyrius test`, `cyrius bench tests/akshara.bcyr`, the fuzz
harness and the aarch64 leg as `.github/workflows/ci.yml` runs them, and
`cyrius distlib` and `cyrius distlib gpt2` (CI fails on a stale `dist/`).

## Start here

### Encode long texts in safe pieces, with the same ids

**Today.** `tok_encode` uses the fast rank-ordered encoder (`_enc_ranked`,
[architecture 003](../architecture/003-rank-ordered-encoder.md)) only for 2 to
`ENC_MAX` (8,192) bytes. A longer text makes one full pass per merge: 581 ms for
1 MiB with 512 merges (1.3.0), and 31.5 s at the 64 MiB loader cap (1.1.2). attn11
pays this when it loads a BPE checkpoint (`src/persist.cyr`) and again when it
streams a corpus into a shard (`src/stream.cyr`).

This was filed under 2.0 because running the encoder on a whole corpus needs 12
bytes of scratch per byte, 768 MiB at the cap. It does not, if the text is cut
where no merge can cross.

**Approach.** A merge can cross a position only if some token holds those two
neighbouring base ids side by side. Any other position is a safe cut.

1. Once per call, clear a table of 256 × 256 flags and fill it from the merge
   table: for each merge (l, r), mark the pair (last base id of l, first base id
   of r). Keep the first and last base id of each token while going through the
   merges.
2. Take up to `ENC_MAX` bytes and step back to the last unmarked pair. Encode that
   piece with `_enc_ranked` and continue after it.
3. If a window has no safe cut (a long run of one letter, say), or the merge table
   is not well-founded, run today's passes over the whole text.

**Take care with:**

- *Base ids, not raw bytes.* Unseen bytes share id 0.
- *The merge table, not `g_tok_bytes`.* `tok_encode` does not require the spans to
  be rebuilt.
- *A `g_char2id` entry of `g_bpe_base` or more.* `corpus_set` never writes one, but
  the table is public and the fuzz harness overwrites it. Such an id has no row in
  the flags and may equal a merge's id, so run today's passes. Check the 256
  entries once per call.
- *A piece that returns −1* (one-byte output, an id above 255). Return −1; do not
  add it to the count.
- *A piece of one byte.* `_enc_ranked` needs at least two, so write its base id.
- *Memory.* Allocate the 64 KiB of flags once. The allocator never frees.
- *The rank table.* `_enc_ranked` builds it on every call. Build it once per
  `tok_encode` call instead.
- *The tests of the passes.* They reach the passes with texts longer than `ENC_MAX`
  (architecture 003, mutants M4b, M6b and M6c), which will now go through the
  pieces. Add cases that still reach the passes: a table that is not well-founded,
  and a window with no safe cut.

Measured 2026-12-22 in a scratch prototype, with identical ids, on a quiet Ryzen 7
5800H. The text was the suite's pseudo-text, not a real corpus. The prototype still
built the rank table once per piece:

| Text | today | in pieces |
|---|---:|---:|
| 1 MiB, 512 merges | 388 ms | 84 ms |
| the same, on a busy machine | 919 ms | 169 ms |
| 8 MiB, 512 merges | 3,071 ms | 667 ms |
| 1 MiB, 64 merges | 104 ms | 54 ms |

210 of 729 base-id pairs were unsafe, and a cut never stepped back more than 8
bytes.

**First step.** Write the flag builder after `_enc_ranked` in `src/tok.cyr`, then a
piece loop in `tok_encode` for n > `ENC_MAX`.

**Done when.**

- The golden digests and `tests/reference.cyr` agree at all three output widths.
- The fuzz harness compares pieces with passes on random merges, unseen bytes, and
  one-byte runs longer than `ENC_MAX`.
- The `tok_encode 1MiB rebuild u16 (512 merges)` row is at least 3 times faster than
  the old code in the same session, and the only new allocation is the flags.
- An attn11 BPE checkpoint resumes to identical ids.
- Architecture 003 and the comment above `tok_encode` describe the cuts. Today both
  say that the corpus rebuild runs the passes.

**Sources.** GitHub's `bpe` crate splits at positions no token can span
([README](https://raw.githubusercontent.com/github/rust-gems/main/crates/bpe/README.md),
[article](https://blog.github.com/ai-and-ml/llms/so-many-tokens-so-little-time-introducing-a-faster-more-flexible-byte-pair-tokenizer/)).
Read them for the idea; the code here is our own.

## Standing work

- **Toolchain and dependency realigns** as patch releases whenever the cyrius
  pin moves. The pin, `lib/` (`cyrius lib sync --full`) and `cyrius.lock`
  (regenerated from scratch) change in one commit.
- **CI action pins.** Keep third-party actions on their current releases,
  pinned by commit SHA (the tag's `^{}` commit from `git ls-remote`). akshara
  moved softprops/action-gh-release to v3.0.4 ahead of rosnet and tyche, which
  still pin v3.0.3, and they follow when they are next touched.

## Waiting: the next vocabularies

Nobody has asked for one, and the issues folder holds no open request. Each waits
for a named model and a consumer's request. Each would be a further entry in the
pretrained profile (`src/gpt2.cyr`), as
[ADR 0003](../adr/0003-smollm2-style-tokenizers.md) prescribes,
with ids checked against the model's own tokenizer on a fixed text set.

### The Llama-2 family (SentencePiece-style BPE)

**Waits for** a request from anukulana. It already imports TinyLlama-1.1B, but its
text command refuses the tokenizer because it "has a normalizer", so the model
runs on ids only.

**What it needs.** This is BPE, not the unigram model. TinyLlama's
[`tokenizer.json`](https://huggingface.co/TinyLlama/TinyLlama-1.1B-Chat-v1.0/raw/main/tokenizer.json)
has 32,000 tokens and 61,249 merges, no pre-tokenizer, byte fallback, and one
start token. The text gets a leading U+2581, and every space becomes U+2581. So
the whole text is one piece. The heap encoder `_g2_bpe` can hold that (its caps
are 262,144 tokens and merges); the rank encoder in `src/tok.cyr` cannot (512
merges). New work:

- a loader for plain UTF-8 token strings (today's un-maps GPT-2's byte alphabet);
- characters as start symbols, with `<0xNN>` byte tokens for the rest;
- the two normalizer steps, the start token, and decoding.

**First step when asked.** An ADR, then the normalizer and byte fallback on short
strings with a fixed id list.

**Done when.** Ids equal the reference on emoji, runs of spaces, line breaks and
invalid UTF-8; decoding returns the text; TinyLlama continues a prompt in text.

### Qwen's and MiniCPM5's word splitting

**Waits for** anukulana to import one of these models. rupantara must first
support a head size of its own for MiniCPM5-1B and Qwen3-0.6B.

**What it needs.** Both are byte-level BPE and fit the caps (151,387 and 129,794
merges). What is new is the split pattern:

- contractions match in any case;
- a word may start with one character that is not a letter, digit or line break;
- punctuation takes the line breaks after it, and runs of line breaks are their
  own piece;
- Qwen splits digits one at a time and normalizes to NFC first (cyrius's
  `unicode` leaf has `str_normalize`);
- MiniCPM5 splits digits in runs of one to three and puts `<s>` before the text;
- both have added tokens outside the main vocabulary (26 and 510).

Read from the two `tokenizer.json` files
([Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/resolve/main/tokenizer.json),
[MiniCPM5-1B](https://huggingface.co/openbmb/MiniCPM5-1B/resolve/main/tokenizer.json)).

**Done when.** Ids match the reference on digits, accents, mixed scripts and line
breaks.

### A tokenizer for a local embedding model

**Waits for** mneme or hoosh to choose a model. mneme's roadmap names none, but its
code names all-MiniLM-L6-v2 with 384 dimensions (`mneme/src/search_embedder.cyr`).
The model decides the tokenizer:

- *all-MiniLM-L6-v2 and other small BERT models* use WordPiece, with lowercasing
  and accent handling
  ([its file](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/raw/main/tokenizer.json)).
  That is a new algorithm here, in a bundle of its own, and rupantara would need
  an encoder forward.
- *Qwen3-Embedding-0.6B* needs only the Qwen splitting above. It gives vectors of
  32 to 1,024 numbers, so 384 would fit, but it is a change of model for mneme to
  decide.

**Done when.** The consumer's roadmap names the model and its licence, and this
entry becomes an item with a fixed text set to match.

## Looked at and not worth it

- **A faster `bpe_learn` that skips blocks without the pair.** With at most 512
  merges every learned pair is frequent, so nearly every block would hold one.
  Reasoned, not measured.
- **Learning merges from a sample of the corpus.** Changes the vocabulary, and so
  every checkpoint.
- **An Aho-Corasick or last-token-table encoder.** Linear, but safe pieces remove
  the slow pass with code that exists.
- **A unigram tokenizer.** No model imported here uses it.
- **Raising the 512-merge cap in 1.x.** It is frozen into consumers' buffers and
  file formats (see *Larger caps* below). Pretrained vocabularies have their own
  path.

## 2.0.0 backlog — needs a semantics or surface change

- **Remove the per-merge O(n) pass from `bpe_learn`.** At the 64 MiB loader cap
  with K = 512 it takes 45.7 s, because each merge rewrites the whole store. A
  per-pair position index removes that pass but costs several bytes per token
  (gigabytes at the cap), breaking the fixed-allocation budget consumers size
  for.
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
  invalidates every trained checkpoint. This is about the trainable tokenizer in
  `src/tok.cyr`; a new pretrained entry leaves it alone.

## Small corrections to make

- `docs/development/state.md`, consumer lines: anukulana, attn11, prajna, tarka
  and tentib all declare 1.3.3. tarka is no longer only "intended", and anukulana
  uses the GPT-2 profile.
- `README.md` says "two consumers"; there are five.
- `docs/development/issues/`: all three requests are resolved (1.3.1, 1.3.2 and
  1.3.3). Move them to `issues/archived/`, so that an empty folder means no open
  request, and fix the links in `CHANGELOG.md`, `state.md`, ADR 0002, ADR 0003 and
  the repro file.
