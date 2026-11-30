"""Run script for posts/osqf-archive-python.

Executes the post's code blocks in a fresh temp folder and prints each block's
output under a marker, so the post's outputs are pasted from a real run.

    python _runs/osqf_py.py [png_out_dir]

OSQF_DB_CACHE=<path> reuses an already downloaded notes.duckdb (iteration only;
the final run downloads from the pinned release URL).
"""
import os
import shutil
import sys
import tempfile
import subprocess

png_dir = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
work = tempfile.mkdtemp(prefix="osqf_py_run_")
os.chdir(work)


def mark(name):
    print(f"\n#### {name} ####")


# ---- block: setup ----
mark("setup")
import duckdb
import pandas as pd

pd.set_option("display.width", 120)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_colwidth", 56)

URL = "https://github.com/travisjakel/osqf-archive/releases/download/v0.1/notes.duckdb"
cache = os.environ.get("OSQF_DB_CACHE", "")
if cache:
    shutil.copyfile(cache, "notes.duckdb")
else:
    subprocess.run(["curl", "-sSL", "-o", "notes.duckdb", URL], check=True)
print("source:", "cache copy" if cache else URL)
print("bytes:", os.path.getsize("notes.duckdb"))

con = duckdb.connect("notes.duckdb", read_only=True)
con.execute("INSTALL fts; LOAD fts;")
print(con.sql("""
    SELECT table_name FROM duckdb_tables()
    WHERE schema_name = 'main' ORDER BY table_name
""").df()["table_name"].tolist())

# ---- block: shape ----
mark("shape")
print(con.sql("""
    SELECT count(*)                                   AS agenda_rows,
           count(*) FILTER (slug IN (FROM notes SELECT slug)) AS with_note,
           min(year) AS first_year, max(year) AS last_year,
           count(DISTINCT year)                       AS conferences
    FROM talks
""").df().to_string(index=False))
print(con.sql("""
    SELECT section, count(*) AS chunks, round(avg(length(text))) AS avg_chars
    FROM chunks GROUP BY section HAVING count(*) > 1 ORDER BY chunks DESC, section
""").df().to_string(index=False))

# ---- block: bm25 ----
mark("bm25")
BM25 = """
    SELECT slug, section, chunk_id, score
    FROM (SELECT slug, section, chunk_id,
                 fts_main_chunks.match_bm25(chunk_id, $q) AS score
          FROM chunks WHERE section <> 'Source')
    WHERE score IS NOT NULL
"""


def keyword_search(q, k=5):
    return con.execute(f"""
        WITH hits AS ({BM25})
        SELECT t.year, t.speaker, left(t.title, 50) AS title, round(max(h.score), 2) AS bm25
        FROM hits h JOIN talks t USING (slug)
        GROUP BY ALL ORDER BY bm25 DESC LIMIT $k
    """, {"q": q, "k": k}).df()


print(keyword_search("covariance shrinkage").to_string(index=False))

# ---- block: vector ----
mark("vector")
NEIGHBOURS = """
    SELECT a.slug, b.slug AS other,
           array_cosine_similarity(a.embedding, b.embedding) AS cosine,
           row_number() OVER (PARTITION BY a.slug ORDER BY
               array_cosine_similarity(a.embedding, b.embedding) DESC) AS r
    FROM chunks a JOIN chunks b
      ON a.section = 'Topics' AND b.section = 'Topics' AND a.slug <> b.slug
"""


def more_like(slug, k=5):
    return con.execute(f"""
        WITH n AS ({NEIGHBOURS})
        SELECT t.year, t.speaker, left(t.title, 50) AS title, round(n.cosine, 3) AS cosine
        FROM n JOIN talks t ON t.slug = n.other
        WHERE n.slug = $slug AND n.r <= $k ORDER BY n.r
    """, {"slug": slug, "k": k}).df()


print(con.execute("SELECT year, speaker, title FROM talks WHERE slug = $s",
                  {"s": "2014__michael_kapler"}).df().to_string(index=False))
print(more_like("2014__michael_kapler").to_string(index=False))

# ---- block: overlap ----
mark("overlap")
print(con.execute(f"""
    WITH n AS ({NEIGHBOURS}),
    vec AS (SELECT slug, other FROM n WHERE r <= 10),
    graph AS (SELECT slug, related_slug AS other FROM related_talks WHERE rank <= 5),
    per_talk AS (
        SELECT g.slug, count(*) AS graph_picks, count(v.other) AS also_in_vector_top10
        FROM graph g LEFT JOIN vec v ON v.slug = g.slug AND v.other = g.other
        WHERE g.slug IN (SELECT slug FROM vec)
        GROUP BY g.slug
    )
    SELECT count(*) AS talks, sum(graph_picks) AS graph_picks,
           sum(also_in_vector_top10) AS also_in_vector_top10,
           round(sum(also_in_vector_top10) / sum(graph_picks), 3) AS share
    FROM per_talk
""").df().to_string(index=False))

# ---- block: hubs ----
mark("hubs")
print(con.sql("""
    SELECT t.year, t.speaker, left(t.title, 52) AS title, count(*) AS recommended_from
    FROM related_talks r JOIN talks t ON t.slug = r.related_slug
    GROUP BY ALL ORDER BY recommended_from DESC, t.year LIMIT 8
""").df().to_string(index=False))

# ---- block: chart ----
mark("chart")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

per_year = con.sql("""
    SELECT year, count(*) AS agenda_rows,
           count(*) FILTER (slug IN (FROM notes SELECT slug)) AS with_note
    FROM talks GROUP BY year ORDER BY year
""").df()
print(per_year.to_string(index=False))

fig, ax = plt.subplots(figsize=(8, 4.2), dpi=120)
ax.bar(per_year["year"], per_year["agenda_rows"], color="#c9d6e2", width=0.75, label="agenda rows")
ax.bar(per_year["year"], per_year["with_note"], color="#2f6f9f", width=0.75, label="talks with a note")
ax.set_title("The archive by conference year", loc="left")
ax.set_ylabel("count")
ax.set_xticks(range(2009, 2026, 2))
ax.legend(frameon=False)
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
fig.text(0.01, 0.01, "Source: osqf-archive v0.1 notes.duckdb. Nothing archived for 2020 and 2021.",
         fontsize=8, color="#555555")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(os.path.join(png_dir, "osqf-archive-by-year.png"), facecolor="white")
print("wrote osqf-archive-by-year.png")

con.close()
mark("done")
import matplotlib as mpl

print("python", sys.version.split()[0], "| duckdb", duckdb.__version__, "| pandas", pd.__version__,
      "| matplotlib", mpl.__version__)
