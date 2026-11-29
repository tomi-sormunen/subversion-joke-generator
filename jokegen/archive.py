"""Read and write the batch archive served by GitHub Pages.

Layout:
  docs/data/index.json            list of batch summaries, newest first
  docs/data/batches/<id>.json     one file per generation run, posts in rank order
  docs/data/feedback.json         {"<batch id>/<post index>": "up" | "down"},
                                  written by the site's rating buttons
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "docs" / "data"
INDEX_PATH = DATA_DIR / "index.json"
BATCH_DIR = DATA_DIR / "batches"
FEEDBACK_PATH = DATA_DIR / "feedback.json"


def load_index() -> list[dict]:
    if not INDEX_PATH.exists():
        return []
    return json.loads(INDEX_PATH.read_text())


def load_batch(batch_id: str) -> dict:
    return json.loads((BATCH_DIR / f"{batch_id}.json").read_text())


def recent_links(n_batches: int) -> set[str]:
    links = set()
    for entry in load_index()[:n_batches]:
        links |= {p["article"]["link"] for p in load_batch(entry["id"])["posts"] if p["article"]}
    return links


def rated_posts(limit: int) -> tuple[list[str], list[str]]:
    """Texts of the most recently rated posts: (liked, disliked), newest first."""
    ratings = json.loads(FEEDBACK_PATH.read_text())
    liked, disliked = [], []
    batches: dict[str, dict] = {}
    # Keys start with the batch id, a timestamp, so reverse sort is newest first.
    for key in sorted(ratings, reverse=True):
        batch_id, index = key.rsplit("/", 1)
        if batch_id not in batches:
            batches[batch_id] = load_batch(batch_id)
        text = batches[batch_id]["posts"][int(index)]["text"]
        bucket = liked if ratings[key] == "up" else disliked
        if len(bucket) < limit:
            bucket.append(text)
    return liked, disliked


def save_batch(batch: dict) -> Path:
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    path = BATCH_DIR / f"{batch['id']}.json"
    if path.exists():
        raise FileExistsError(f"Batch {batch['id']} already exists")
    path.write_text(json.dumps(batch, indent=2, ensure_ascii=False) + "\n")
    index = load_index()
    index.insert(0, {"id": batch["id"], "generated_at": batch["generated_at"], "count": len(batch["posts"])})
    INDEX_PATH.write_text(json.dumps(index, indent=2) + "\n")
    return path
