"""Scheduled run: fetch news, write candidates, rank them, save the batch.

Usage: python -m jokegen
"""

import anthropic

from . import archive
from .config import load_config
from .generate import Feedback, pick, rank_candidates, write_candidates
from .news import fetch_all


def main() -> None:
    config = load_config()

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

    batch = archive.build_batch("scheduled", posts, ranking, picked, articles, served_by)
    print(f"Saved {archive.save_batch(batch)}")
    archive.print_batch(batch)


if __name__ == "__main__":
    main()
