# blog

Source of <https://travisjakel.github.io/blog/>. Readers should go to the live site.

A [Quarto](https://quarto.org) website. Pushing to `main` runs
`.github/workflows/publish.yml`, which renders the site and deploys it to the
`gh-pages` branch.

```bash
quarto preview      # local preview
quarto render       # build into _site/
```

## Feeds

Three full-content RSS feeds:

| feed | contents | used by |
|---|---|---|
| `index.xml` | every post | readers |
| `r.xml` | posts with the category `R` | R-bloggers |
| `python.xml` | posts with the category `Python` | Python-bloggers, Planet Python |

A post joins a feed through its `categories:` front matter, so give every R post the
category `R` and every Python post the category `Python`.

## Posts

- Code blocks are not executed at render time (`freeze: true` in
  `posts/_metadata.yml`). The output shown in a post is pasted from a real run.
- The scripts that produce those outputs live in `_runs/`. Quarto does not render
  folders that start with an underscore.
- Images are saved as files next to the post. No base64 images: the aggregators
  reject them.
