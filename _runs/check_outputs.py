"""Check that every output line shown in a post exists in its captured run output.

    python _runs/check_outputs.py <post.qmd> <run.out.txt>

A post shows output as lines starting with "#> ". Each such line, with the prefix
removed and trailing spaces dropped, must appear as a line of the run output.
Exits 1 and lists the lines that do not.
"""
import io
import sys

post, out = sys.argv[1], sys.argv[2]
have = {ln.rstrip() for ln in io.open(out, encoding="utf-8").read().splitlines()}
have |= {ln.strip() for ln in have}
missing, n = [], 0
for i, ln in enumerate(io.open(post, encoding="utf-8").read().splitlines(), 1):
    if ln.startswith("#> "):
        n += 1
        body = ln[3:].rstrip()
        if body not in have and body.strip() not in have:
            missing.append((i, body))
print(f"{post}: {n} output lines, {len(missing)} not found in {out}")
for i, body in missing:
    print(f"  line {i}: {body[:110]}")
sys.exit(1 if missing else 0)
