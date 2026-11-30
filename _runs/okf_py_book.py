"""Run script for posts/iml-book-python.

Clones Christoph Molnar's Interpretable Machine Learning book into a fresh temp
folder, converts it to an OKF bundle with the post's code, and runs the post's
commands against the okf-ingest release installed in this interpreter.

    <fresh venv with `pip install okf-ingest`>/python _runs/okf_py_book.py [out_dir]

out_dir receives iml-graph.html (for the post's screenshot). The embedding
blocks need a server that serves nomic-embed-text.
"""
import importlib.metadata as md
import os
import shutil
import subprocess
import sys
import tempfile

out_dir = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
work = tempfile.mkdtemp(prefix="okf_py_book_")
os.chdir(work)
OKF = [sys.executable, "-m", "okf"]


def mark(name):
    print(f"\n#### {name} ####", flush=True)


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    out = (r.stdout + r.stderr).rstrip()
    print(out, flush=True)
    return r.returncode


mark("versions")
print("okf-ingest", md.version("okf-ingest"), "| python", sys.version.split()[0])

mark("clone")
subprocess.run(["git", "clone", "-q", "--depth", "1",
                "https://github.com/christophM/interpretable-ml-book", "src"], check=True)
sh(["git", "-C", "src", "log", "-1", "--format=%h %ad", "--date=short"])
print("qmd chapters:", len([f for f in os.listdir("src/manuscript") if f.endswith(".qmd")]))

# ---- block: convert (the post's code, verbatim) ----
mark("convert")
import os, re, shutil
SRC, OUT, AT = "src/manuscript", "iml-okf", "2026-07-07T00:00:00Z"   # the book's last commit
PARTS = {
  "Foundations": ["intro","interpretability","goals","overview","data"],
  "Interpretable Models": ["limo","logistic","extend-lm","tree","rules","rulefit"],
  "Local Model-Agnostic Methods": ["ceteris-paribus","ice","lime","counterfactual","anchors","shapley","shap"],
  "Global Model-Agnostic Methods": ["pdp","ale","interaction","decomposition","feature-importance","lofo","global","proto"],
  "Neural Network Interpretation": ["cnn-features","pixel-attribution","detecting-concepts","adversarial","influential"],
  "Beyond the Methods": ["evaluation","storytime","future","translations"],
  "Back Matter": ["cite","acknowledgements"],
  "Appendix": ["what-is-machine-learning","math-terms","r-packages","references"],
}
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
pslug = lambda p: "part-" + re.sub(r"[^a-z0-9]+", "-", p.lower())
yq = lambda s: "'" + s.replace("'", "''") + "'"         # YAML single-quoted string

def clean(lines):                                       # keep prose; links come from structure
    out = []
    for ln in lines:
        if re.match(r"^\s*(\{\{<|:::)", ln): continue   # drop Quarto directives
        ln = re.sub(r"\s*\{#[^}]+\}\s*$", "", ln)       # strip {#label} from headings
        ln = re.sub(r"!\[[^]]*\]\([^)]*\)", "", ln)     # remove image embeds
        out.append(re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", ln))  # de-link to prose
    return out

def first_sentence(body):                               # becomes the description
    for ln in body:
        if ln.strip() and not ln.startswith("#"):
            return re.sub(r"([.!?]).*$", r"\1", ln.strip())[:200]
    return ""

def fm(type_, title, desc):
    return ["---", f"type: {type_}", f"title: {yq(title)}", f"description: {yq(desc)}",
            f'generated: {{ by: "process:convert", at: "{AT}" }}',
            "tags: [interpretable-ml]", "---", ""]

def write(name, lines):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

for part, stubs in PARTS.items():                       # one concept per chapter
    for stub in stubs:
        raw = open(os.path.join(SRC, stub + ".qmd"), encoding="utf-8").read().splitlines()
        h1 = next((l for l in raw if re.match(r"^#\s", l)), "# " + stub)
        title = re.sub(r"\{#[^}]+\}", "", re.sub(r"^#\s+", "", h1)).strip()
        body = clean(raw)
        write(stub + ".md", fm(part, title, first_sentence(body)) + body)

for part, stubs in PARTS.items():                       # one concept per Part, linking its chapters
    write(pslug(part) + ".md", fm("Part", part, f"Chapters in the {part} part.") +
          [f"# {part}", ""] + [f"- [{s}]({s}.md)" for s in stubs])

write("index.md", ["---", 'okf_version: "0.3"', "title: Interpretable Machine Learning",   # bundle metadata
                   "description: Christoph Molnar's book on making black box models explainable, one concept per chapter.",
                   "license: CC-BY-NC-SA-4.0", "---", "",
                   "# Interpretable Machine Learning", ""] + [f"- [{p}]({pslug(p)}.md)" for p in PARTS])
write("log.md", ["# Bundle history", "", "## 2026-11-30", "",
                 "- Converted from the Quarto sources of *Interpretable Machine Learning*."])
print("files written:", len(os.listdir(OUT)))

mark("validate")
rc = sh(OKF + ["validate", "iml-okf"])
print("exit code:", rc)

mark("ingest_cli")
sh(OKF + ["ingest", "iml-okf", "--db", "iml.duckdb"])

mark("ingest_py")
import okf
con, summary = okf.ingest("iml-okf", db_path="iml.duckdb")
print(summary)
print(con.execute("""SELECT type, count(*) n FROM okf_concept WHERE reserved = FALSE
               GROUP BY type ORDER BY n DESC, type""").fetchall())

mark("sql")
print(con.execute("""
    SELECT c.title, length(c.body) AS chars
    FROM okf_concept c
    WHERE c.type = 'Local Model-Agnostic Methods'
    ORDER BY chars DESC
""").df().to_string(index=False))

mark("doctor")
rc = sh(OKF + ["doctor", "iml-okf"])
print("exit code:", rc)

mark("graph")
sh(OKF + ["graph", "iml-okf", "--out", "iml-graph.html"])
print("iml-graph.html bytes:", os.path.getsize("iml-graph.html"))
if out_dir:
    shutil.copyfile("iml-graph.html", os.path.join(out_dir, "iml-graph.html"))

mark("rag")
print(okf.embed(con), "chunks embedded")
for path, title, chunk, score, text in okf.rag_search(
        con, "How are Shapley values used to explain a prediction?", k=4):
    print(f"[{score:.3f}] {path}#{chunk}  {title}")
con.close()

mark("done")
