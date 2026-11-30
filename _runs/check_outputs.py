"""Check that the output shown in a post is what its captured run printed.

    python _runs/check_outputs.py <post.qmd> <run.out.txt>

A post shows output as lines starting with "#> ". Consecutive such lines form a
block. Each block must appear in the run output as CONSECUTIVE lines, in the
same order (trailing spaces ignored). A line-by-line check is not enough: two
tables can hold rows that start the same way, and a row copied into the wrong
table still "exists" somewhere in the output.
Exits 1 and lists the blocks that do not match.
"""
import io
import sys

post, out = sys.argv[1], sys.argv[2]
have = [ln.rstrip() for ln in io.open(out, encoding="utf-8").read().splitlines()]
have_stripped = [ln.strip() for ln in have]


def find_block(block):
    n = len(block)
    for src in (have, have_stripped):
        want = block if src is have else [b.strip() for b in block]
        for i in range(len(src) - n + 1):
            if src[i:i + n] == want:
                return True
    return False


blocks, cur, start = [], [], 0
for i, ln in enumerate(io.open(post, encoding="utf-8").read().splitlines(), 1):
    if ln.startswith("#> "):
        if not cur:
            start = i
        cur.append(ln[3:].rstrip())
    elif cur:
        blocks.append((start, cur)); cur = []
if cur:
    blocks.append((start, cur))

bad = [(s, b) for s, b in blocks if not find_block(b)]
n_lines = sum(len(b) for _, b in blocks)
print(f"{post}: {len(blocks)} output blocks ({n_lines} lines), {len(bad)} not found as a run of consecutive lines in {out}")
for s, b in bad:
    print(f"  block at line {s} ({len(b)} lines), first line: {b[0][:100]}")
sys.exit(1 if bad else 0)
