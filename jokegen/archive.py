"""Read and write the batch archive served by GitHub Pages.

Layout:
  docs/data/index.json            list of batch summaries, newest first
  docs/data/batches/<id>.json     one file per generation run
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "docs" / "data"
INDEX_PATH = DATA_DIR / "index.json"
BATCH_DIR = DATA_DIR / "batches"


def load_index() -> list[dict]:
    if not INDEX_PATH.exists():
        return []
    return json.loads(INDEX_PATH.read_text())


def recent_links(n_batches: int) -> set[str]:
    links = set()
    for entry in load_index()[:n_batches]:
        batch = json.loads((BATCH_DIR / f"{entry['id']}.json").read_text())
        links |= {p["article"]["link"] for p in batch["posts"] if p["article"]}
    return links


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
