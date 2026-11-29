"""Run one generation: fetch news, write candidates, rank them, save the batch.

Usage: python -m jokegen
"""

import tomllib
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from . import archive
from .generate import Feedback, pick, rank_candidates, write_candidates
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

    liked, disliked = archive.rated_posts(config["feedback_examples"])
    feedback = Feedback(liked=liked, disliked=disliked)
    print(f"Feedback examples: {len(liked)} liked, {len(disliked)} disliked")

    client = anthropic.Anthropic()
    model, effort = config["model"], config["effort"]
    posts, served_by = write_candidates(
        client, model, effort, articles,
        config["candidate_news_posts"], config["candidate_freeform_posts"], feedback,
    )
    ranking = rank_candidates(client, model, effort, posts, articles, feedback)
    picked = pick(posts, ranking, config["news_posts"], config["freeform_posts"])

    now = datetime.now(timezone.utc)
    batch = {
        "id": now.strftime("%Y-%m-%d-%H%M"),
        "generated_at": now.isoformat(timespec="seconds"),
        "model": served_by,
        "posts": [
            {
                "kind": posts[r.index].kind,
                "text": posts[r.index].text,
                "length": weighted_length(posts[r.index].text),
                "angle": posts[r.index].angle,
                "picked": r.index in picked,
                "editor_note": r.note,
                "article": None
                if posts[r.index].article_index is None
                else {
                    "title": articles[posts[r.index].article_index].title,
                    "link": articles[posts[r.index].article_index].link,
                    "source": articles[posts[r.index].article_index].source,
                    "published": articles[posts[r.index].article_index].published,
                },
            }
            for r in ranking
        ],
    }
    path = archive.save_batch(batch)
    print(f"Saved {path}")
    for rank, p in enumerate(batch["posts"], 1):
        mark = "*" if p["picked"] else " "
        print(f"\n{mark}#{rank} [{p['kind']}, {p['length']} chars] {p['text']}")


if __name__ == "__main__":
    main()
