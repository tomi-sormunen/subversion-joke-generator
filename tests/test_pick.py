from jokegen.generate import Post, RankedPost, pick


def _post(kind):
    return Post(kind=kind, article_index=0 if kind == "news" else None, text="x", angle="y")


def test_pick_fills_quota_in_rank_order():
    posts = [_post("news"), _post("news"), _post("freeform"), _post("news"), _post("freeform")]
    ranking = [RankedPost(index=i, note="") for i in (3, 1, 0, 4, 2)]
    assert pick(posts, ranking, news=2, freeform=1) == {3, 1, 4}
