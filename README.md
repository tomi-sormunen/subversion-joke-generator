# subversion-joke-generator

Generates "subversion of expectations" joke posts for X, mostly based on current news, twice a week.

> "so long suckers! I rev up my motorcycle and create a huge cloud of smoke. when the cloud dissipates im lying completely dead on the pavement."

## How it works

1. **Mondays and Thursdays** a GitHub Actions workflow (`.github/workflows/generate.yml`) runs `python -m jokegen`.
2. It pulls recent articles from the RSS feeds in `config.toml` and skips stories used in recent batches.
3. Claude gets the numbered article list and a style guide with the reference jokes. It returns structured JSON with posts that each point to an article index, so links always come from the feed and are never made up by the model.
4. Each post's length is checked with X's weighted character rules (`jokegen/xcount.py`). Any post over 280 is sent back to be shortened.
5. The batch is saved to `docs/data/batches/<id>.json` and listed in `docs/data/index.json`, then committed.
6. GitHub Pages serves `docs/`: the latest batch, older batches in a dropdown, a source link per post, a character count, a **Copy** button and a **Post on X** button that opens a pre-filled composer.

## Setup

1. **API key**: in the repo, go to Settings → Secrets and variables → Actions and add `ANTHROPIC_API_KEY`.
2. **Pages**: go to Settings → Pages, choose Source "Deploy from a branch", branch `main`, folder `/docs`.
3. **First run**: go to Actions → "Generate posts" → Run workflow.

## Run locally

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
ANTHROPIC_API_KEY=... .venv/bin/python -m jokegen
cd docs && python -m http.server   # open http://localhost:8000
```

## Configuration (`config.toml`)

| Key | Meaning |
|---|---|
| `model`, `effort` | Claude model and effort level |
| `news_posts`, `freeform_posts` | How many posts of each kind per batch (default 2 + 1) |
| `max_article_age_hours` | Ignore articles older than this |
| `articles_per_feed` | Cap per feed, which keeps the prompt small |
| `dedupe_last_batches` | Don't reuse stories from this many recent batches |
| `[[feeds]]` | RSS feeds (name + url) |

The joke style lives in `SYSTEM_PROMPT` in `jokegen/generate.py`. That's the main thing to tune.
