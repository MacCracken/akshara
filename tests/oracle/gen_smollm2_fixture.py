#!/usr/bin/env python3
"""Generate tests/fixtures/smollm2_v1.bin: SmolLM2's vocabulary and merges, and cases with the
pieces and ids SmolLM2's own tokenizer gives them, for the `digits` group of tests/gpt2.tcyr
(gpt2_tok_encode_digits).

One-shot, DISPOSABLE-VENV tool, like gen_gpt2_fixture.py. The fixture is committed as test
data; this script is committed for reproducibility only. Python is never a build, run or test
dependency.

    python3 -m venv /tmp/oracle-venv
    /tmp/oracle-venv/bin/pip install tokenizers regex
    /tmp/oracle-venv/bin/python -I tests/oracle/gen_smollm2_fixture.py /tmp/smollm2-tok \\
        tests/fixtures/smollm2_v1.bin

The first argument is a directory holding vocab.json, merges.txt and tokenizer.json from
HuggingFaceTB/SmolLM2-135M at revision 93efa2f097d58c2a74874c7e644dbc9b0cee75a2 (the revision
anukulana pins; Apache-2.0). Its tokenizer.json pre-tokenizer is

    Sequence [Digits { individual_digits: true },
              ByteLevel { add_prefix_space: false, use_regex: true }]

with no normalizer and no post-processor. Two tokenizers are run on every case and must agree:
  - a reference written here from that definition: every numeric character (\\p{N}: Unicode
    Nd, Nl and No, the set Rust's char::is_numeric tests, which HF's Digits uses) is a piece
    of its own; GPT-2's pattern runs within each run of other characters; then GPT-2's bpe()
    loop. It takes the bytes decoded with surrogateescape, so a byte that is not UTF-8 is a
    character of its own (not numeric).
  - HF tokenizers (tokenizer.json), on every case that is valid UTF-8.
SmolLM2's vocabulary has no single-byte token for 21 bytes (0x04 0x06 0x13 0x14 0x16 0x1d
0xc0 0xc1 0xf1 0xf2 0xf5..0xff), and its BPE has no unk_token and no byte fallback: HF drops
such a byte before the merges, and so does the reference (the bytes on either side become
neighbours). Those cases do not decode back to their text.
The expected ids are the reference's. HF recognizes its added tokens (<|endoftext|> and 16
others) inside text and akshara does not; the one case holding one records HF as not agreeing.

Fixture format v1 (gen_gpt2_fixture.py's), little-endian, no padding:
    8 bytes  magic "AKGPT2F1"
    u32      n_tokens, then per id:   u32 len, the vocab.json spelling (UTF-8)
    u32      n_merges, then per rank: u32 len, the merges.txt line "left right"
    u32      n_cases, then per case:
        u32  flags: bit 0 HF tokenizers agrees (bit 1, tiktoken, is never set here)
        u32  text length, the text bytes
        u32  n_pieces, u32 piece byte length * n_pieces
        u32  n_ids, u32 id * n_ids
"""
import json
import random
import struct
import sys

import regex
from tokenizers import Tokenizer

src, dst = sys.argv[1], sys.argv[2]
vocab = json.load(open(src + "/vocab.json", encoding="utf-8"))
lines = open(src + "/merges.txt", encoding="utf-8").read().split("\n")
assert lines[0].startswith("#version")
merges = [line for line in lines[1:] if line]
byid = {i: s for s, i in vocab.items()}
assert sorted(byid) == list(range(len(byid)))
hf = Tokenizer.from_file(src + "/tokenizer.json")
pre = json.load(open(src + "/tokenizer.json", encoding="utf-8"))["pre_tokenizer"]
assert pre["type"] == "Sequence"
assert pre["pretokenizers"][0] == {"type": "Digits", "individual_digits": True}, pre
assert pre["pretokenizers"][1]["type"] == "ByteLevel" and pre["pretokenizers"][1]["use_regex"]
assert pre["pretokenizers"][1]["add_prefix_space"] is False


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
DIGITS = regex.compile(r"\p{N}|\P{N}+")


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
    segs = DIGITS.findall(text)
    assert "".join(segs) == text
    pieces = []
    for s in segs:
        pieces.extend(p.encode("utf-8", "surrogateescape") for p in PAT.findall(s))
    ids = []
    for p in pieces:
        # a byte with no single-byte token is dropped before the merges (HF's BPE with no
        # unk_token and no byte fallback skips a character it has no id for), so the bytes
        # on either side of it become neighbours and may merge
        word = "".join(B2U[c] for c in p if B2U[c] in vocab)
        if word:
            ids.extend(vocab[t] for t in bpe(word))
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
        if special:
            assert h != ids, b
        else:
            assert h == ids, (b, h, ids)
            flags |= 1
    cases.append((flags, b, lens, ids))


HAND = [
    "Hello world", "don't I'll we're they've I'm he'd it's", "'S 'Re 'LL", "a's''s'",
    "12345 678 3rd", " 42", "a  b", "a\n\nb", "a \nb", "\t\tx", "x   ", "   x", "a b",
    "a　　b", "a 　b", "!!! ...?!", " (x)", "naïve café Straße",
    "Москва 東京 한국어", "हिन्दी", "x² ½ Ⅻ ٣",
    "\U0001F642\U0001F44D\U0001F3FD", "é", "\x1c\x1f", "a\u0085b", "'", "a 's", "x\r\ny", " ",
    "The quick brown fox jumps over the lazy dog.",
    "def fib(n):\n    if n < 2:\n        return n\n    return fib(n - 1) + fib(n - 2)\n",
    '{"name": "akshara", "version": "1.3.2", "tags": ["bpe", "gpt2"]}',
    "https://example.com/path?q=hello%20world&x=1#frag",
    "On 2026-12-12 at 03:45, 1,234,567.89 units cost $12.50 (≈€11.9).",
    # the digit split: spaces, letters and punctuation around numbers, and Unicode numbers
    "a  1", "a 1", "1 a", "abc123def", "x1y2z3", "  123  ", "1\n2\n3", "1.5e-10", "-42", "+3.14",
    "0x1F 0b1010 0o17", "v2.0.1", "year 1999, 2000 and 2026", "١٢٣ ٤٥٦", "௧௨௩", "५६७",
    "Ⅰ Ⅱ Ⅲ Ⅳ", "½ ¾ ⅓ ⅛", "² ³ ¹", "①②③", "一二三", "〇", "x²+y²=z²", "H₂O", "10⁶",
    "\U0001D7CE\U0001D7CF\U0001D7D0", "🔟", "12345678901234567890", " 007", "'99", "it's 9 o'clock",
]
for s in HAND:
    add(s.encode("utf-8"))
add("Hello<|endoftext|>World 42".encode("utf-8"), special=True)
for b in [b"a\x80b", b"\xc3", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xc0\xaf", b"\xe2\x82",
          b"1\x802", b" \x80\x81 7", bytes(range(256)), b"\xff" * 9, b"caf\xe9 au lait 3"]:
    add(b)
pool = list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") * 3 \
    + list("0123456789") * 4 \
    + list("     \t\n\r'''.,!?;:-_()[]{}\"/\\@#$%^&*+=<>|~`") \
    + ["'s", "'t", "'re", "'ve", "'m", "'ll", "'d", "'S", " ", "　", " ", "\u0085", "é",
       "ß", "ü", "ñ", "Ж", "я", "中", "文", "日本", "한",
       "\U0001F642", "\U0001F44D\U0001F3FD", "́", "²", "½", "Ⅻ", "٣", "€",
       "…", "—", "“", "”", "​", "﻿", "Ω", "π", "١", "٢", "௧", "५", "③", "₇", "⁹", "〇", "一"]
rng = random.Random(4321)
for _ in range(1500):
    add("".join(rng.choice(pool) for _ in range(rng.randint(0, 40))).encode("utf-8"))
raw = {i: bytes(U2B[c] for c in s) for i, s in byid.items()}
rng = random.Random(77)
nspecial = 17                                    # ids 0..16 are the added tokens
for i in range(nspecial):
    assert byid[i].startswith("<") and byid[i].endswith(">"), byid[i]
for _ in range(500):
    add(b"".join(raw[rng.randrange(nspecial, len(byid))] for _ in range(rng.randint(1, 8))))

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
withdig = sum(1 for c in cases if regex.search(r"\p{N}", c[1].decode("utf-8", "surrogateescape")))
print("cases %d (HF agrees on %d; the reference alone on %d; %d hold a numeric character), %d bytes"
      % (len(cases), sum(1 for c in cases if c[0] == 1), sum(1 for c in cases if c[0] == 0), withdig, len(out)))
