"""One-off run: find the story behind a free-text request, write takes on it,
rank them, save the batch.

Usage: python -m jokegen.oneoff "a topic, or an article URL"
"""

import sys

import anthropic

from . import archive
from .config import load_config
from .generate import Feedback, pick, rank_candidates, write_oneoff
from .research import find_article


def main(request: str) -> None:
    request = request.strip()
    if not request:
        raise ValueError("Request is empty")
    config = load_config()
    client = anthropic.Anthropic()
    model, effort = config["model"], config["effort"]

    article = find_article(client, model, effort, request)
    print(f"Story: {article.title} ({article.source}) {article.link}")

    liked, disliked = archive.rated_posts(config["feedback_examples"])
    feedback = Feedback(liked=liked, disliked=disliked)
    posts, served_by = write_oneoff(
        client, model, effort, article, request, config["oneoff_candidates"], feedback
    )
    ranking = rank_candidates(client, model, effort, posts, [article], feedback)
    picked = pick(posts, ranking, news=1, freeform=0)

    batch = archive.build_batch("oneoff", posts, ranking, picked, [article], served_by, request)
    print(f"Saved {archive.save_batch(batch)}")
    archive.print_batch(batch)


if __name__ == "__main__":
    main(sys.argv[1])
