# Run script for posts/okf-r-duckdb. Runs the post's code blocks in a fresh temp
# folder and prints each block's output under a marker.
#
#   Rscript --vanilla _runs/okf_r_intro.R
#
# OKF_LIB=<dir> loads okf from that library (the final run installs okf from
# r-universe into a temp library and points OKF_LIB at it, so the output comes
# from the released package and not from a development install).
# The embedding block needs a server that serves nomic-embed-text.

lib <- Sys.getenv("OKF_LIB", "")
if (nzchar(lib)) .libPaths(c(lib, .libPaths()))
work <- file.path(tempdir(), "okf_r_intro"); dir.create(work, showWarnings = FALSE); setwd(work)
options(width = 110, datatable.print.class = FALSE)
mark <- function(x) cat("\n#### ", x, " ####\n", sep = "")

mark("versions")
suppressWarnings({
library(okf)
library(DBI)
library(data.table)
})
repo <- packageDescription("okf")$Repository          # where this build of okf came from
cat("okf", as.character(packageVersion("okf")), "| built from:", if (is.null(repo)) "a local source install" else repo, "\n")

mark("clone")
system2("git", c("clone", "-q", "--depth", "1",
                 "https://github.com/open-knowledge-format/open-knowledge-format.git"))
cat(system2("git", c("-C", "open-knowledge-format", "log", "-1", "--format=%h", "--date=short"),
            stdout = TRUE), "\n")

## ---- block: validate ----
mark("validate")
B   <- "open-knowledge-format/bundles/acme_retail"
rd  <- okf_read(B)
val <- as.data.table(okf_validate(rd))
print(val[, .N, by = .(severity, rule)])

## ---- block: ingest ----
mark("ingest")
res <- okf_ingest(B, db_path = "kb.duckdb")
str(res$summary)
con <- res$con

mark("catalog")
print(dbGetQuery(con, "SELECT okf_version, title, n_concepts, conformant FROM okf_bundle"))
concepts <- as.data.table(dbGetQuery(con, "SELECT path, type, title FROM okf_concept WHERE NOT reserved"))
print(concepts[, .N, by = type][order(-N, type)])

## ---- block: links ----
mark("links")
links <- as.data.table(dbGetQuery(con, "SELECT src_path, dst_path, kind, target FROM okf_link"))
print(links[, .N, by = .(kind, target)][order(-N, kind)])
print(links[kind == "superseded_by", .(src_path, dst_path)])

mark("impact")
print(okf_impact(con, "policies/revenue-recognition.md")$inbound)
print(links[dst_path == "policies/revenue-recognition.md", .(src_path, kind)][order(src_path)])

## ---- block: trust ----
mark("trust")
tr <- as.data.table(okf_trust(rd))
print(tr[!is.na(status), .(path, status, trust_tier, verified_at, is_current)])

mark("search")
hits <- as.data.table(okf_search(con, "gross margin"))
print(hits[!is.na(type), .(path, title)])
hits <- as.data.table(okf_search(con, "gross margin", current_only = TRUE))
print(hits[!is.na(type), .(path, title)])

## ---- block: context ----
mark("context")
ctx <- okf_context(con, query = "how is revenue recognized", max_tokens = 1500)
print(ctx$est_tokens)
print(ctx$included)
print(length(ctx$omitted))

## ---- block: rag ----
mark("rag")
print(okf_embed(con))
hits <- as.data.table(okf_rag(con, "how is revenue recognized?", k = 3))
print(hits[, .(path, title, score = round(score, 3))])
dbDisconnect(con, shutdown = TRUE)

## ---- block: url ----
mark("url")
btc <- okf_ingest("https://github.com/open-knowledge-format/open-knowledge-format.git",
                  subdir = "bundles/crypto_bitcoin", db_path = "btc.duckdb")
print(as.data.table(btc$summary[c("n_concepts", "conformant", "errors", "warnings", "links_total", "links_broken")]))
dbDisconnect(btc$con, shutdown = TRUE)

mark("done")
cat("R", as.character(getRversion()), "| okf", as.character(packageVersion("okf")),
    "| duckdb", as.character(packageVersion("duckdb")), "| data.table", as.character(packageVersion("data.table")), "\n")
