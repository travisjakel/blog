# Run script for posts/iml-book-r. Clones Christoph Molnar's Interpretable Machine
# Learning book into a fresh temp folder, converts it to an OKF bundle with the
# post's code, and runs the post's blocks.
#
#   Rscript --vanilla _runs/okf_r_book.R [out_dir]
#
# out_dir receives iml-graph.html (for the post's screenshot).
# OKF_LIB=<dir> loads okf from that library (final run: a temp library installed
# from r-universe). The embedding block needs a server serving nomic-embed-text.

out_dir <- commandArgs(trailingOnly = TRUE)[1]
if (!is.na(out_dir)) out_dir <- normalizePath(out_dir, winslash = "/", mustWork = TRUE)
lib <- Sys.getenv("OKF_LIB", "")
if (nzchar(lib)) .libPaths(c(lib, .libPaths()))
work <- Sys.getenv("OKF_WORK", file.path(tempdir(), "okf_r_book"))   # OKF_WORK keeps the files
dir.create(work, showWarnings = FALSE, recursive = TRUE); setwd(work)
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
                 "https://github.com/christophM/interpretable-ml-book", "src"))
cat(system2("git", c("-C", "src", "log", "-1", "--format=%h"), stdout = TRUE), "\n")
cat("qmd chapters:", length(list.files("src/manuscript", pattern = "\\.qmd$")), "\n")

## ---- block: convert (the post's code, verbatim) ----
mark("convert")
src <- "src/manuscript"; out <- "iml-okf"; at <- "2026-07-07T00:00:00Z"   # the book's last commit
parts <- list(
  "Foundations" = c("intro","interpretability","goals","overview","data"),
  "Interpretable Models" = c("limo","logistic","extend-lm","tree","rules","rulefit"),
  "Local Model-Agnostic Methods" = c("ceteris-paribus","ice","lime","counterfactual","anchors","shapley","shap"),
  "Global Model-Agnostic Methods" = c("pdp","ale","interaction","decomposition","feature-importance","lofo","global","proto"),
  "Neural Network Interpretation" = c("cnn-features","pixel-attribution","detecting-concepts","adversarial","influential"),
  "Beyond the Methods" = c("evaluation","storytime","future","translations"),
  "Back Matter" = c("cite","acknowledgements"),
  "Appendix" = c("what-is-machine-learning","math-terms","r-packages","references"))
unlink(out, recursive = TRUE); dir.create(out)
pslug <- function(p) paste0("part-", gsub("[^a-z0-9]+", "-", tolower(p)))
yq    <- function(s) paste0("'", gsub("'", "''", s, fixed = TRUE), "'")   # YAML single-quoted string

clean <- function(x) {                                # keep prose; links come from structure
  x <- x[!grepl("^\\s*(\\{\\{<|:::)", x)]             # drop Quarto directives
  x <- sub("\\s*\\{#[^}]+\\}\\s*$", "", x)            # strip {#label} from headings
  x <- gsub("!\\[[^]]*\\]\\([^)]*\\)", "", x)         # remove image embeds
  gsub("\\[([^]]+)\\]\\([^)]*\\)", "\\1", x)          # de-link to prose
}
first_sentence <- function(body) {                    # becomes the description
  ln <- body[nzchar(trimws(body)) & !startsWith(body, "#")][1]
  if (is.na(ln)) "" else substr(sub("([.!?]).*$", "\\1", trimws(ln)), 1, 200)
}
fm <- function(type, title, desc) c(
  "---", paste0("type: ", type), paste0("title: ", yq(title)), paste0("description: ", yq(desc)),
  sprintf('generated: { by: "process:convert", at: "%s" }', at),
  "tags: [interpretable-ml]", "---", "")
put <- function(name, lines) {                        # UTF-8, LF line endings
  con <- file(file.path(out, name), "wb"); on.exit(close(con))
  writeLines(enc2utf8(lines), con, sep = "\n", useBytes = TRUE)
}

for (part in names(parts)) for (stub in parts[[part]]) {          # one concept per chapter
  raw   <- readLines(file.path(src, paste0(stub, ".qmd")), warn = FALSE, encoding = "UTF-8")
  h1    <- grep("^#\\s", raw, value = TRUE)[1]                    # three chapters have no H1
  title <- if (is.na(h1)) stub else trimws(gsub("\\{#[^}]+\\}", "", sub("^#\\s+", "", h1)))
  body  <- clean(raw)
  put(paste0(stub, ".md"), c(fm(part, title, first_sentence(body)), body))
}
for (part in names(parts))                                         # one concept per Part
  put(paste0(pslug(part), ".md"), c(fm("Part", part, sprintf("Chapters in the %s part.", part)),
      paste0("# ", part), "", sprintf("- [%s](%s.md)", parts[[part]], parts[[part]])))

put("index.md", c("---", 'okf_version: "0.3"', "title: Interpretable Machine Learning",   # bundle metadata
  "description: Christoph Molnar's book on making black box models explainable, one concept per chapter.",
  "license: CC-BY-NC-SA-4.0", "---", "",
  "# Interpretable Machine Learning", "", sprintf("- [%s](%s.md)", names(parts), pslug(names(parts)))))
put("log.md", c("# Bundle history", "", "## 2026-11-30", "",
  "- Converted from the Quarto sources of *Interpretable Machine Learning*."))
cat("files written:", length(list.files(out)), "\n")

## ---- block: ingest ----
mark("ingest")
res <- okf_ingest("iml-okf", db_path = "iml.duckdb")
print(as.data.table(res$summary[c("n_concepts", "conformant", "errors", "warnings", "links_total", "links_broken")]))
con <- res$con

mark("sql")
concepts <- as.data.table(dbGetQuery(con, "SELECT path, type, title, length(body) AS chars
                                           FROM okf_concept WHERE NOT reserved"))
print(concepts[, .(chapters = .N, chars = sum(chars)), by = type][order(-chars)])
print(concepts[type == "Local Model-Agnostic Methods", .(title, chars)][order(-chars)])

## ---- block: doctor ----
mark("doctor")
d <- okf_doctor(con)
print(d$score)
print(length(d$by_rule))

## ---- block: graph ----
mark("graph")
okf_graph_html(con, "iml-graph.html")
print(file.size("iml-graph.html"))
if (!is.na(out_dir)) invisible(file.copy("iml-graph.html", file.path(out_dir, "iml-graph.html"), overwrite = TRUE))

## ---- block: rag ----
mark("rag")
print(okf_embed(con))
hits <- as.data.table(okf_rag(con, "How are Shapley values used to explain a prediction?", k = 4))
print(hits[, .(score = round(score, 3), path, title)])
dbDisconnect(con, shutdown = TRUE)

mark("done")
cat("R", as.character(getRversion()), "| okf", as.character(packageVersion("okf")),
    "| duckdb", as.character(packageVersion("duckdb")), "| data.table", as.character(packageVersion("data.table")), "\n")
