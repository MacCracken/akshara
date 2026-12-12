# 004 — The GPT-2 encoder: pieces by hand, merges by heap, and why its ids are GPT-2's

`src/gpt2.cyr` reproduces GPT-2's tokenizer without a regex engine and without
`encoder.py`'s per-round loop. Both substitutions are exact, under conditions this
note states. The oracle group of `tests/gpt2.tcyr` checks them against HF
tokenizers, tiktoken and `encoder.py` on GPT-2's real vocabulary.

## Pieces: the pattern, scanned by hand

GPT-2 merges inside the matches of

    's|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+

found left to right. At each position the engine takes the **first alternative
that matches**, not the longest, and each class run is greedy. Every character
is in exactly one of four classes — letter, number, white space, other — so some
alternative always matches and the pieces tile the text. `_g2_piece_end` tries
them in the pattern's order:

1. An ASCII apostrophe followed by `s`, `t`, `m`, `d`, `re`, `ve` or `ll`, lower
   case only, is a contraction piece. An apostrophe in any other position is an
   "other" character, so `!'s` is `!'` then `s`: the run that started at `!`
   swallows the apostrophe.
2. A U+0020 space followed by a letter, number or other character joins the run
   of that class after it. No other white space joins anything.
3. A letter, number or other character starts a run of its class.
4. A white-space run that reaches the end of the text is one piece. Otherwise
   `\s+(?!\S)` backs off by one character, so a run of two or more becomes all
   of it but its **last character**, which starts the next piece. That character
   may be several bytes long, such as U+3000.
5. A single white-space character before a non-space is `\s+` on its own.

## Classes: Unicode 17.0 and White_Space

- **Letter and number** are the general categories L\* and N\*, read from the
  stdlib's Unicode 17.0 table through `unicode_category`. ASCII takes a fast path.
- **White space** is the White_Space property: U+0009–U+000D, U+0020, U+0085,
  U+00A0, U+1680, U+2000–U+200A, U+2028, U+2029, U+202F, U+205F and U+3000.
  Probing every scalar through HF's GPT-2 pre-tokenizer gives exactly these 25
  code points. U+001C–U+001F, which Python's `str.isspace` counts, are "other".
- **The one known difference from HF tokenizers 0.23.3** is 4,657 code points
  assigned in Unicode 17.0 that HF's regex tables predate and class as "other":
  4,644 letters and 13 numbers, measured 2026-12-12. Text using them can split
  differently from HF; the fixture contains none.
- **A byte that starts no well-formed UTF-8 sequence** is one "other" character.
  Well-formed excludes overlong forms, encoded surrogates and anything past
  U+10FFFF. This is what `encoder.py` sees when the bytes are decoded with
  Python's `surrogateescape`. Because each such byte is its own character, a
  greedy "decode, or take one byte" scan gives the same characters as Python's
  maximal-subpart error handling.

## Merges: a heap, and when it equals encoder.py's loop

Within a piece, `_g2_bpe` repeatedly merges the adjacent pair with the lowest
merge rank, taking the leftmost of equal rank first, until no adjacent pair is a
merge. The order comes from a min-heap of `rank << 32 | position`. Entries go
stale when a neighbour merges; on pop, an entry is used only if its position is
still live and its pair still has that rank. This is HF tokenizers' order: its
`Word::merge_all` keeps a heap of (rank, position) with the same tie-break.

`encoder.py` instead runs rounds: find the lowest-rank pair present, merge every
occurrence of it left to right, repeat. The two agree when every merge is
**well-founded** (its parts are single bytes or results of earlier merges) and
**makes a token no other merge makes**:

1. **A merge only creates pairs of higher rank.** Merging rank `r` makes token
   `R`. Any merge that uses `R` as a part has a rank above the rank that made
   `R`, which is `r` because only one merge makes it. Pairs not touching `R` are
   unchanged. So the heap empties every rank-`r` entry before it reaches a higher
   rank, as a round does.
2. **Within a rank, leftmost-first equals left to right.** Occurrences of
   `(a, b)` with `a ≠ b` cannot overlap. A run of `a` under `(a, a)` pairs from
   its first element in both: after the heap merges at `p`, the entry at `p + 1`
   is dead. No new `(a, b)` pair can form during the rank, because every new
   adjacency involves the merge result.
3. **Every current pair has a heap entry.** Each pair is pushed when it is
   created, so the next valid pop is the lowest-rank pair present, as a round
   chooses.

GPT-2's table meets both conditions: merge `r` makes id `256 + r` for all 50,000
merges. `gpt2_tok_load` requires well-foundedness (-6). It does not require the
second condition. On a table that breaks it, akshara follows HF's heap order;
`encoder.py`'s rounds may differ there, and so may HF.

The heap makes a piece O(n log n), where the loop is O(n²). The heap group checks
the heap against a verbatim `encoder.py` loop (`ref_bpe` in `tests/gpt2.tcyr`) on
seeded random tables that meet both conditions, including 6,000-byte single
pieces. Two mutants are caught there: a tie-break that takes the rightmost
position, and skipping the stale-entry check.
