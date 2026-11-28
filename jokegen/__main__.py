"""Run one generation: fetch news, write posts, save the batch.

Usage: python -m jokegen
"""

import tomllib
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from . import archive
from .generate import generate_posts
from .news import fetch_all
from .xcount import weighted_length

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.toml"


def main() -> None:
    config = tomllib.loads(CONFIG_PATH.read_text())

    used = archive.recent_links(config["dedupe_last_batches"])
    articles = [
        a
        for a in fetch_all(config["feeds"], config["articles_per_feed"], config["max_article_age_hours"])
        if a.link not in used
    ]
    print(f"{len(articles)} candidate articles")

    posts, served_by = generate_posts(
        anthropic.Anthropic(),
        config["model"],
        config["effort"],
        articles,
        config["news_posts"],
        config["freeform_posts"],
    )

    now = datetime.now(timezone.utc)
    batch = {
        "id": now.strftime("%Y-%m-%d-%H%M"),
        "generated_at": now.isoformat(timespec="seconds"),
        "model": served_by,
        "posts": [
            {
                "kind": p.kind,
                "text": p.text,
                "length": weighted_length(p.text),
                "angle": p.angle,
                "article": None
                if p.article_index is None
                else {
                    "title": articles[p.article_index].title,
                    "link": articles[p.article_index].link,
                    "source": articles[p.article_index].source,
                    "published": articles[p.article_index].published,
                },
            }
            for p in posts
        ],
    }
    path = archive.save_batch(batch)
    print(f"Saved {path}")
    for p in batch["posts"]:
        print(f"\n[{p['kind']}, {p['length']} chars] {p['text']}")


if __name__ == "__main__":
    main()
