# Run script for posts/osqf-archive-r. Executes the post's code blocks in a fresh
# temp folder and prints each block's output under a marker, so the post's outputs
# can be pasted from a real run.
#
#   Rscript --vanilla _runs/osqf_r.R [png_out_dir]
#
# OSQF_DB_CACHE=<path> reuses an already downloaded notes.duckdb (iteration only;
# the final run downloads from the pinned release URL).

png_dir <- commandArgs(trailingOnly = TRUE)[1]
if (is.na(png_dir)) png_dir <- getwd()
png_dir <- normalizePath(png_dir, winslash = "/", mustWork = TRUE)
work <- file.path(tempdir(), "osqf_r_run")
dir.create(work, showWarnings = FALSE)
setwd(work)
options(width = 110, datatable.print.class = FALSE, datatable.print.trunc.cols = FALSE)
mark <- function(x) cat("\n#### ", x, " ####\n", sep = "")

## ---- block: setup ----
mark("setup")
suppressWarnings({
library(DBI)
library(duckdb)
library(data.table)
})

url <- "https://github.com/travisjakel/osqf-archive/releases/download/v0.1/notes.duckdb"
cache <- Sys.getenv("OSQF_DB_CACHE", "")
if (nzchar(cache)) file.copy(cache, "notes.duckdb", overwrite = TRUE) else
  download.file(url, "notes.duckdb", mode = "wb", quiet = TRUE)
cat("source:", if (nzchar(cache)) "cache copy" else url, "\n")
cat("bytes:", file.size("notes.duckdb"), "\n")

con <- dbConnect(duckdb("notes.duckdb", read_only = TRUE))
invisible(dbExecute(con, "INSTALL fts; LOAD fts;"))
print(dbGetQuery(con, "SELECT table_name FROM duckdb_tables()
                      WHERE schema_name = 'main' ORDER BY table_name")$table_name)

## ---- block: about ----
mark("about")
about <- as.data.table(dbGetQuery(con, "SELECT * FROM about_info"))
print(about[key %in% c("version", "built", "n_talks_manifest", "n_notes", "n_chunks")])

## ---- block: talks ----
mark("talks")
talks <- as.data.table(dbGetQuery(con, "SELECT * FROM talks"))
noted <- dbGetQuery(con, "SELECT slug FROM notes")$slug
talks[, has_note := slug %in% noted]
print(talks[, .(agenda_rows = .N, with_note = sum(has_note)), keyby = year])
print(talks[, .(agenda_rows = .N, with_note = sum(has_note))])

## ---- block: speakers ----
mark("speakers")
print(talks[has_note == TRUE & nzchar(speaker),
            .(talks = .N, first = min(year), last = max(year)),
            by = speaker][order(-talks, speaker)][1:12])

## ---- block: search ----
mark("search")
osqf_search <- function(query, k = 5) {
  sql <- "
    SELECT slug, section, score
    FROM (SELECT slug, section, fts_main_chunks.match_bm25(chunk_id, ?) AS score
          FROM chunks WHERE section <> 'Source')
    WHERE score IS NOT NULL
    ORDER BY score DESC"
  hits <- as.data.table(dbGetQuery(con, sql, params = list(query)))
  best <- hits[, .(score = max(score), section = section[which.max(score)]), by = slug]
  best <- merge(best, talks[, .(slug, year, speaker, title)], by = "slug")
  best[order(-score)][seq_len(min(k, .N)), .(year, speaker, title = substr(title, 1, 52), section, score = round(score, 2))]
}
print(osqf_search("regime switching"))
print(osqf_search("garch optimizer starting values"))

## ---- block: note ----
mark("note")
methods <- dbGetQuery(con, "SELECT text FROM chunks
                            WHERE slug = '2015__alexander_mcneil' AND section = 'Methods'")$text
cat(methods, "\n")

## ---- block: trend ----
mark("trend")
term_by_year <- function(term) {
  sql <- "
    SELECT DISTINCT c.slug
    FROM chunks c
    WHERE c.section <> 'Source'
      AND fts_main_chunks.match_bm25(c.chunk_id, ?, conjunctive := 1) IS NOT NULL"
  hit <- dbGetQuery(con, sql, params = list(term))$slug
  talks[has_note == TRUE, .(term = term, talks = .N, hits = sum(slug %in% hit)), keyby = year]
}
terms <- c("garch", "bayesian", "machine learning", "high frequency")
trend <- rbindlist(lapply(terms, term_by_year))
trend[, share := hits / talks]
print(dcast(trend, year ~ term, value.var = "hits"))
print(trend[, .(talks_matching = sum(hits)), by = term])

library(ggplot2)
p <- ggplot(trend, aes(year, share)) +
  geom_col(fill = "#2f6f9f", width = 0.75) +
  facet_wrap(~term, ncol = 2) +
  scale_y_continuous(labels = function(x) paste0(round(100 * x), "%")) +
  labs(x = NULL, y = "share of that year's talks with a note",
       title = "What the conference talked about, 2009 to 2025",
       subtitle = "Talks whose derived note matches the term (full-text index, all words required)",
       caption = "Source: osqf-archive v0.1 notes.duckdb. No conference talks archived for 2020 and 2021.") +
  theme_minimal(base_size = 12) +
  theme(panel.grid.minor = element_blank(), plot.title.position = "plot")
ggsave(file.path(png_dir, "osqf-terms-by-year.png"), p, width = 8, height = 5, dpi = 120, bg = "white")
cat("wrote", file.path(basename(png_dir), "osqf-terms-by-year.png"), "\n")

## ---- block: related ----
mark("related")
related <- as.data.table(dbGetQuery(con, "SELECT * FROM related_talks"))
show_related <- function(s) {
  r <- merge(related[slug == s], talks[, .(related_slug = slug, year, speaker, title)], by = "related_slug")
  r[order(rank), .(rank, year, speaker, title = substr(title, 1, 60), lift)]
}
print(talks[slug == "2009__diethelm_wuertz", .(year, speaker, title)])
print(show_related("2009__diethelm_wuertz"))

## ---- block: experts ----
mark("experts")
experts <- as.data.table(dbGetQuery(con, "SELECT * FROM experts"))
print(experts[entity == "topics/portfolio_optimization", .(rank, speaker, n_talks, score)])
print(experts[, .(entities = uniqueN(entity), rows = .N)])

## ---- block: similar ----
mark("similar")
print(talks[slug == "2013__kris_boudt", .(year, speaker, title)])
similar <- as.data.table(dbGetQuery(con, "
  SELECT b.slug, max(array_cosine_similarity(a.embedding, b.embedding)) AS cosine
  FROM chunks a, chunks b
  WHERE a.chunk_id = '2013__kris_boudt::Topics'
    AND b.section = 'Topics' AND b.slug <> a.slug
  GROUP BY b.slug ORDER BY cosine DESC LIMIT 5"))
print(merge(similar, talks[, .(slug, year, speaker, title = substr(title, 1, 55))], by = "slug")[
  order(-cosine), .(year, speaker, title, cosine = round(cosine, 3))])

## ---- block: papers ----
mark("papers")
print(as.data.table(dbGetQuery(con, "SELECT kind, count(*) AS links, count(DISTINCT slug) AS talks
                                     FROM paper_links GROUP BY kind ORDER BY links DESC")))

dbDisconnect(con, shutdown = TRUE)
mark("done")
cat("R", as.character(getRversion()), "| duckdb", as.character(packageVersion("duckdb")),
    "| data.table", as.character(packageVersion("data.table")), "\n")
