"""Run script for posts/okf-python-rag.

Runs the post's shell commands and Python blocks in a fresh temp folder, against
the okf-ingest release installed in the interpreter that runs this script, and
prints each block's output under a marker.

    <fresh venv with `pip install okf-ingest`>/python _runs/okf_py_intro.py

The embedding blocks need an embedding server that serves nomic-embed-text
(Ollama by default; okf reads OLLAMA_URL / LLM_EMBED_URL / LLM_LOCAL_BACKEND).
"""
import importlib.metadata as md
import os
import subprocess
import sys
import tempfile

work = tempfile.mkdtemp(prefix="okf_py_intro_")
os.chdir(work)
OKF = [sys.executable, "-m", "okf"]
SPEC = "https://github.com/open-knowledge-format/open-knowledge-format.git"
B = "open-knowledge-format/bundles/acme_retail"


def mark(name):
    print(f"\n#### {name} ####", flush=True)


def sh(args, show=True):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    out = (r.stdout + r.stderr).rstrip().replace(work.replace("\\", "/") + "/", "").replace(work + os.sep, "")
    if show:
        print(out, flush=True)
    return r.returncode, out


mark("versions")
print("okf-ingest", md.version("okf-ingest"), "| python", sys.version.split()[0])

mark("clone")
sh(["git", "clone", "-q", "--depth", "1", SPEC])
rc, head = sh(["git", "-C", "open-knowledge-format", "log", "-1", "--format=%h %ad", "--date=short"])

mark("validate")
rc, _ = sh(OKF + ["validate", B])
print("exit code:", rc)

mark("ingest")
sh(OKF + ["ingest", B, "--db", "kb.duckdb"])

mark("python_catalog")
import duckdb

con = duckdb.connect("kb.duckdb")
print(con.sql("SELECT okf_version, title, n_concepts, conformant FROM okf_bundle").fetchall())
print(con.sql("""
    SELECT type, count(*) AS n FROM okf_concept
    WHERE NOT reserved GROUP BY type ORDER BY n DESC, type
""").df().to_string(index=False))
print(con.sql("""
    SELECT kind, target, count(*) AS n FROM okf_link
    GROUP BY ALL ORDER BY n DESC, kind
""").df().to_string(index=False))
print(con.sql("""
    SELECT src_path, dst_path FROM okf_link WHERE kind = 'superseded_by'
""").fetchall())

mark("impact")
import okf

imp = okf.impact(con, "policies/revenue-recognition.md")
print(imp["inbound"])

mark("trust")
sh(OKF + ["trust", B])

mark("search")
for flag in (False, True):
    print("current_only =", flag)
    for path, type_, title in okf.search(con, "gross margin", current_only=flag):
        if type_:                       # skip the directory index pages
            print("  ", path, "|", title)

mark("context")
ctx = okf.context(con, query="how is revenue recognized", max_tokens=1500)
print(ctx["est_tokens"], "tokens")
print("included:", ctx["included"])
print("omitted: ", ctx["omitted"])

mark("rag")
print(okf.embed(con), "chunks embedded")
for path, title, chunk, score, text in okf.rag_search(con, "how is revenue recognized?", k=3):
    print(f"[{score:.3f}] {path}#{chunk}  {title}")
con.close()

mark("url")
sh(OKF + ["ingest", SPEC, "--subdir", "bundles/crypto_bitcoin", "--db", "btc.duckdb"])

mark("done")
print("spec repo at", head)
