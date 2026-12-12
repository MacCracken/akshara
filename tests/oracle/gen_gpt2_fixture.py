#!/usr/bin/env python3
"""Generate tests/fixtures/gpt2_v1.bin: GPT-2's vocabulary and merges, and cases with the
pieces and ids GPT-2's own tokenizers give them, for the `oracle` group of tests/gpt2.tcyr.

One-shot, DISPOSABLE-VENV tool. The fixture is committed as test data; this script is
committed for reproducibility only. Python is never a build, run or test dependency.

    python3 -m venv /tmp/oracle-venv
    /tmp/oracle-venv/bin/pip install tokenizers tiktoken regex huggingface_hub
    /tmp/oracle-venv/bin/python -I tests/oracle/gen_gpt2_fixture.py /tmp/gpt2-tok \
        tests/fixtures/gpt2_v1.bin

The first argument is a directory holding vocab.json, merges.txt and tokenizer.json from
openai-community/gpt2 at revision 607a30d783dfa663caf39e06633721c8d4cfcd7e (the revision
anukulana pins), e.g. fetched with huggingface_hub.hf_hub_download(..., revision=...).

Three tokenizers are run on every case and must agree:
  - OpenAI's encoder.py algorithm (the `regex` pattern + its bpe() loop), over the bytes
    decoded with surrogateescape, so a byte that is not UTF-8 is a character of its own;
  - HF tokenizers (tokenizer.json), on every case that is valid UTF-8;
  - tiktoken's gpt2 encode_ordinary, on every case that is valid UTF-8.
The expected ids are encoder.py's. HF recognizes <|endoftext|> inside text and akshara does
not (it is encode_ordinary); the one case containing it records HF as not agreeing.

Fixture format v1, little-endian, no padding:
    8 bytes  magic "AKGPT2F1"
    u32      n_tokens, then per id:   u32 len, the vocab.json spelling (UTF-8)
    u32      n_merges, then per rank: u32 len, the merges.txt line "left right"
    u32      n_cases, then per case:
        u32  flags: bit 0 HF tokenizers agrees, bit 1 tiktoken agrees
        u32  text length, the text bytes
        u32  n_pieces, u32 piece byte length * n_pieces
        u32  n_ids, u32 id * n_ids
"""
import json
import random
import struct
import sys

import regex
import tiktoken
from tokenizers import Tokenizer

src, dst = sys.argv[1], sys.argv[2]
vocab = json.load(open(src + "/vocab.json", encoding="utf-8"))
lines = open(src + "/merges.txt", encoding="utf-8").read().split("\n")
assert lines[0].startswith("#version")
merges = [line for line in lines[1:] if line]
byid = {i: s for s, i in vocab.items()}
assert sorted(byid) == list(range(len(byid)))
hf = Tokenizer.from_file(src + "/tokenizer.json")
tk = tiktoken.get_encoding("gpt2")


def bytes_to_unicode():
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs]))


B2U = bytes_to_unicode()
U2B = {v: k for k, v in B2U.items()}
RANKS = {tuple(m.split(" ")): r for r, m in enumerate(merges)}
PAT = regex.compile(r"""'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+""")


def bpe(token):
    word = tuple(token)
    while len(word) > 1:
        pairs = set(zip(word, word[1:]))
        big = min(pairs, key=lambda p: RANKS.get(p, float("inf")))
        if big not in RANKS:
            break
        first, second = big
        new = []
        i = 0
        while i < len(word):
            try:
                j = word.index(first, i)
            except ValueError:
                new.extend(word[i:])
                break
            new.extend(word[i:j])
            i = j
            if word[i] == first and i < len(word) - 1 and word[i + 1] == second:
                new.append(first + second)
                i += 2
            else:
                new.append(word[i])
                i += 1
        word = tuple(new)
    return word


def reference(b):
    text = b.decode("utf-8", "surrogateescape")
    pieces = [p.encode("utf-8", "surrogateescape") for p in PAT.findall(text)]
    ids = []
    for p in pieces:
        ids.extend(vocab[t] for t in bpe("".join(B2U[c] for c in p)))
    return [len(p) for p in pieces], ids


cases = []


def add(b, special=False):
    lens, ids = reference(b)
    assert sum(lens) == len(b)
    flags = 0
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        s = None
    if s is not None:
        h = hf.encode(s).ids
        t = tk.encode_ordinary(s)
        assert t == ids, (b, t, ids)
        flags |= 2
        if special:
            assert h != ids, b
        else:
            assert h == ids, (b, h, ids)
            flags |= 1
    cases.append((flags, b, lens, ids))


HAND = [
    "Hello world", "don't I'll we're they've I'm he'd it's", "'S 'Re 'LL", "a's''s'",
    "12345 678 3rd", " 42", "a  b", "a\n\nb", "a \nb", "\t\tx", "x   ", "   x", "a b",
    "a　　b", "a 　b", "!!! ...?!", " (x)", "naïve café Straße",
    "Москва 東京 한국어",
    "हिन्दी", "x² ½ Ⅻ ٣",
    "\U0001F642\U0001F44D\U0001F3FD", "é", "\x1c\x1f", "a\u0085b", "'", "a 's", "x\r\ny", " ",
    "The quick brown fox jumps over the lazy dog.",
    "It was the best of times, it was the worst of times — “so they said”… and then?",
    "def fib(n):\n    if n < 2:\n        return n\n    return fib(n - 1) + fib(n - 2)\n",
    '{"name": "akshara", "version": "1.3.1", "tags": ["bpe", "gpt2"]}',
    "https://example.com/path?q=hello%20world&x=1#frag",
    "On 2026-12-12 at 03:45, 1,234,567.89 units cost $12.50 (≈€11.9).",
    "Bonjour, ça va? Grüße aus München! ¿Qué tal? "
    "Привет, мир! 你好，世界！"
    "こんにちは。안녕하세요.",
    "I ❤️ tokenizers \U0001F916\U0001F680✨ \U0001F468‍\U0001F469‍\U0001F467",
    "  leading\ttab\n\n\n  multiple   spaces   \r\n",
    "antidisestablishmentarianism pneumonoultramicroscopicsilicovolcanoconiosis",
    "a" * 41, "!" * 16, "." * 32, " " * 40 + "x", "\n" * 7,
    "You're, they'll, it'd, I've, we'd; DON'T, Y'ALL",
    "x² + y² = z²; ∑ᵢ αᵢ ≥ 0; ½ ⅓ ¾",
    'fn main() { println!("{}", 42); }',
]
for s in HAND:
    add(s.encode("utf-8"))
add("Hello<|endoftext|>World".encode("utf-8"), special=True)
for b in [b"a\x80b", b"\xc3", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xc0\xaf", b"\xe2\x82",
          b"\xe2\x82\xe2\x82\xac", b" \x80\x81 x", bytes(range(256)), b"\xff" * 9, b"caf\xe9 au lait"]:
    add(b)
pool = list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") * 3 \
    + list("     \t\n\r'''.,!?;:-_()[]{}\"/\\@#$%^&*+=<>|~`") \
    + ["'s", "'t", "'re", "'ve", "'m", "'ll", "'d", "'S", " ", "　", " ", "\u0085", "é",
       "ß", "ü", "ñ", "Ж", "я", "中", "文", "日本", "한",
       "\U0001F642", "\U0001F44D\U0001F3FD", "́", "²", "½", "Ⅻ", "٣", "€",
       "…", "—", "“", "”", "​", "﻿", "Ω", "π"]
rng = random.Random(1234)
for _ in range(1500):
    add("".join(rng.choice(pool) for _ in range(rng.randint(0, 40))).encode("utf-8"))
raw = {i: bytes(U2B[c] for c in s) for i, s in byid.items()}
rng = random.Random(99)
for _ in range(500):
    add(b"".join(raw[rng.randrange(50256)] for _ in range(rng.randint(1, 8))))

out = bytearray(b"AKGPT2F1")
out += struct.pack("<I", len(byid))
for i in range(len(byid)):
    e = byid[i].encode("utf-8")
    out += struct.pack("<I", len(e)) + e
out += struct.pack("<I", len(merges))
for m in merges:
    e = m.encode("utf-8")
    out += struct.pack("<I", len(e)) + e
out += struct.pack("<I", len(cases))
for flags, b, lens, ids in cases:
    out += struct.pack("<II", flags, len(b)) + b
    out += struct.pack("<I", len(lens)) + struct.pack("<%dI" % len(lens), *lens)
    out += struct.pack("<I", len(ids)) + struct.pack("<%dI" % len(ids), *ids)
open(dst, "wb").write(out)
both = sum(1 for c in cases if c[0] == 3)
print("cases %d (all three agree on %d; encoder.py alone on %d), %d bytes"
      % (len(cases), both, sum(1 for c in cases if c[0] == 0), len(out)))
