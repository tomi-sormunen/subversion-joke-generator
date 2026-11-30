# subversion-joke-generator

Generates "subversion of expectations" joke posts for X, mostly based on current news, twice a week.

> "so long suckers! I rev up my motorcycle and create a huge cloud of smoke. when the cloud dissipates im lying completely dead on the pavement."

## How it works

1. **Mondays and Thursdays** a GitHub Actions workflow (`.github/workflows/generate.yml`) runs `python -m jokegen`.
2. It pulls recent articles from the RSS feeds in `config.toml` and skips stories used in recent batches.
3. **Writer:** Claude gets the numbered article list, a style guide with the reference jokes, and your recent 👍/👎 ratings. It drafts 6 candidates (4 news + 2 free-form) as structured JSON. Each post points to an article index, so links always come from the feed and are never made up by the model.
4. Each post's length is checked with X's weighted character rules (`jokegen/xcount.py`). Any post over 280 is sent back to be shortened.
5. **Editor:** a second Claude call ranks every candidate, also using your ratings. The best 2 news + 1 free-form are picked, and the rest are kept as runners-up.
6. The batch is saved to `docs/data/batches/<id>.json` and listed in `docs/data/index.json`, then committed.
7. GitHub Pages serves `docs/`: the picked posts, the runners-up, an archive sidebar (year → month → day) plus a dropdown, a source link per post, the editor's note, a character count, **Copy**, **Post on X**, and 👍/👎 buttons.

## One-off jokes

The **Got a story in mind?** box on the site takes a news topic or an article link. It starts the `One-off joke` workflow (`.github/workflows/oneoff.yml`, `python -m jokegen.oneoff "<request>"`):

1. Claude uses web fetch (for a link) or web search (for a topic) to find the story, then reports the headline, URL and a digest (`jokegen/research.py`).
2. The writer drafts `oneoff_candidates` takes on that story, and the editor ranks them.
3. The result is saved as a batch of type `oneoff` and appears on the page when it's ready, usually in 3–5 minutes. The page checks for it every 30 seconds.

## Rating posts (the feedback loop)

Ratings and one-off requests both need a GitHub token, added under **⚙ Setup** on the site. Use a fine-grained token with access to this repository only, with **Contents: Read and write** (ratings) and **Actions: Read and write** (one-off requests). It is stored only in your browser. You can rate posts in any batch, at any time. Each click commits to `docs/data/feedback.json`. The next run shows your most recent likes and dislikes (`feedback_examples` in the config) to both the writer and the editor.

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
| `candidate_news_posts`, `candidate_freeform_posts` | Candidates drafted per run (default 4 + 2) |
| `news_posts`, `freeform_posts` | How many of them the editor picks (default 2 + 1) |
| `oneoff_candidates` | Takes written per one-off request (default 3) |
| `feedback_examples` | Recent likes (and, separately, dislikes) shown as taste examples |
| `max_article_age_hours` | Ignore articles older than this |
| `articles_per_feed` | Cap per feed, which keeps the prompt small |
| `dedupe_last_batches` | Don't reuse stories from this many recent batches |
| `[[feeds]]` | RSS feeds (name + url) |

The joke style lives in `WRITER_PROMPT` and the judging criteria in `EDITOR_PROMPT`, both in `jokegen/generate.py`. That's the main thing to tune.
