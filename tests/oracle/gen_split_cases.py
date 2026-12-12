#!/usr/bin/env python3
"""Generate the split group of tests/gpt2.tcyr: GPT-2 pre-tokenizer cases and their pieces.

One-shot, DISPOSABLE-VENV tool. The expected pieces are what OpenAI's encoder.py sees: the
`regex` module running GPT-2's pattern over the text decoded with surrogateescape (so a byte
that is not UTF-8 is one character of its own). Its output is pasted into tests/gpt2.tcyr;
Python is never a build or test dependency.

    python3 -m venv /tmp/oracle-venv && /tmp/oracle-venv/bin/pip install regex
    /tmp/oracle-venv/bin/python -I tests/oracle/gen_split_cases.py
"""
import regex

PAT = regex.compile(r"""'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+""")
BS = chr(92)
cases = [
    ("words", "Hello world"),
    ("contractions 1", "don't I'll"), ("contractions 2", "we're they've"), ("contractions 3", "I'm he'd it's"),
    ("upper case is no contraction", "'S 'Re 'LL"), ("apostrophes", "a's''s'"),
    ("digits", "12345 678 3rd"), ("space joins digits", " 42"),
    ("two spaces", "a  b"), ("blank line", "a\n\nb"), ("space then newline", "a \nb"),
    ("tabs", "\t\tx"), ("trailing spaces", "x   "), ("leading spaces", "   x"),
    ("no-break space", "a b"), ("ideographic spaces", "a　　b"),
    ("space then ideographic space", "a 　b"), ("punctuation", "!!! ...?!"),
    ("space joins punctuation", " (x)"),
    ("Latin 1", "naïve café"), ("Latin 2", " Straße"),
    ("Cyrillic", "Москва"), ("CJK", " 東京"),
    ("Hangul", " 한국어"),
    ("Devanagari marks 1", "हिन"), ("Devanagari marks 2", "्दी"),
    ("other numbers", "x² ½ Ⅻ ٣"), ("emoji", "\U0001F642\U0001F44D\U0001F3FD"),
    ("combining mark", "é"), ("not white space", "\x1c\x1f"), ("next line", "a\u0085b"),
    ("lone apostrophe", "'"), ("space apostrophe", "a 's"), ("CRLF", "x\r\ny"), ("one space", " "),
]
bcases = [
    ("continuation byte", b"a\x80b"), ("truncated lead", b"\xc3"), ("encoded surrogate", b"\xed\xa0\x80"),
    ("past U+10FFFF", b"\xf4\x90\x80\x80"), ("overlong", b"\xc0\xaf"), ("truncated 3-byte", b"\xe2\x82"),
    ("bad then good", b"\xe2\x82\xe2\x82\xac"), ("space joins bad bytes", b" \x80\x81 x"),
]
for name, s in cases:
    bcases.append((name, s.encode("utf-8")))


def lit(b):
    out = ""
    for c in b:
        if 32 <= c < 127 and c not in (34, 92):
            out += chr(c)
        else:
            out += BS + "x%02x" % c
    return out


out = []
for name, b in bcases:
    t = b.decode("utf-8", "surrogateescape")
    lens = [len(p.encode("utf-8", "surrogateescape")) for p in PAT.findall(t)]
    assert sum(lens) == len(b)
    assert max(lens) < 256
    out.append('    sp_case("%s", %d, "%s", %d, "%s");' % (lit(b), len(b), lit(bytes(lens)), len(lens), name))
for line in out:
    assert len(line) <= 118, line
print("\n".join(out))
