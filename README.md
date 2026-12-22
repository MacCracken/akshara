# akshara

> अक्षर — *the indivisible unit of text and sound* (lit. "imperishable"); the
> atom-of-writing in Indian linguistics. A sovereign, dependency-light
> **tokenizer** library in [Cyrius](https://github.com/MacCracken/cyrius): raw
> bytes → token ids and back.

akshara is the **text → token-id data layer** extracted from
[attn11](https://github.com/MacCracken/attn11) (the third extraction after
[rosnet](https://github.com/MacCracken/rosnet) and
[tyche](https://github.com/MacCracken/tyche)). It is shared by attn11 (the
SFT/diffusion training reference) and [tarka](https://github.com/MacCracken/tarka)
(the RL/reasoning reference) — one tokenizer, two consumers.

## What it owns

- **Adaptive byte-level vocab** — only the byte values that actually occur
- **Opt-in BPE** (Sennrich et al. 2016) — learn `K` merges, encode, decode; pure
  i64 arithmetic, bit-reproducible across x86_64 / aarch64
- **Packed token store** — width-generic (u8 / u16 / i64) accessors + a streaming
  read path for RAM-independent large corpora
- Checkpoint-facing tokenizer state (vocab / merges / spans) the consumer
  serializes into its own checkpoint blob
- **A pretrained GPT-2 vocabulary** (since 1.3.2) — load GPT-2's 50,257 tokens and
  50,000 merges from `vocab.json` / `merges.txt` or GGUF metadata, and encode / decode
  with the same ids as HF's GPT-2 tokenizer. Its own bundle, `dist/akshara-gpt2.cyr`
  ([ADR 0002](docs/adr/0002-pretrained-gpt2-vocabulary.md)). Since 1.3.3 it also runs
  SmolLM2-style tokenizers: digits split one by one before GPT-2's pattern, and a
  vocabulary missing some byte tokens ([ADR 0003](docs/adr/0003-smollm2-style-tokenizers.md))

## Consuming it

`cyrius distlib` bundles `[lib].modules` into `dist/akshara.cyr`. A consumer:

```toml
[deps.akshara]
git = "https://github.com/MacCracken/akshara"
tag = "1.3.4"
modules = ["dist/akshara.cyr"]
```

then `include "lib/akshara.cyr"`. The bundle leaves a few **consumer-supplied**
symbols unresolved (the rosnet→tyche pattern): `t_alloc` / `t_zero` come from
[`rosnet`](https://github.com/MacCracken/rosnet); the loader / streaming / emit
paths call four hooks — `_putc` / `secure_read_file` / `read_stdin` /
`file_seek` — which the consumer's own tree provides. The **pure** tokenizer path
(`corpus_set` / `bpe_learn` / `tok_encode` / `decode_char`) needs only rosnet + stdlib.
The full surface, error codes included, is in [`docs/api.md`](docs/api.md).

The GPT-2 vocabulary is a separate profile: import `dist/akshara-gpt2.cyr` (alone — it
shares nothing with `dist/akshara.cyr`) and declare the stdlib `unicode` leaf its
`.deps` sidecar lists.

## Build

```sh
cyrius deps                              # resolve stdlib + rosnet
cyrius distlib                           # regenerate dist/akshara.cyr
cyrius distlib gpt2                      # regenerate dist/akshara-gpt2.cyr
cyrius build src/main.cyr build/akshara  # pure-path smoke (vocab / BPE / encode)
./build/akshara
cyrius test                              # golden digests, 1.1.1 oracle, GPT-2 oracle, contracts
CYRIUS_DCE=1 cyrius bench tests/akshara.bcyr
CYRIUS_DCE=1 cyrius bench tests/gpt2.bcyr
```

Every output is bit-identical across releases and across x86_64 / aarch64
([ADR 0001](docs/adr/0001-optimizations-preserve-tokenizer-output.md)); the
latest audit is [`docs/audit/2026-11-09-audit.md`](docs/audit/2026-11-09-audit.md).

## License

GPL-3.0-only
