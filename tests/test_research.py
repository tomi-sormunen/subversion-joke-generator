from types import SimpleNamespace as NS

import pytest

from jokegen.research import find_article

REPORT = {
    "title": "Man records himself stealing smart glasses",
    "url": "https://example.com/glasses",
    "source": "Example News",
    "published": "2026-11-30",
    "summary": "A thief filmed himself.",
}


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append([dict(m) for m in kwargs["messages"]])
        return self.responses.pop(0)


def test_resumes_after_pause_then_returns_reported_article():
    paused = NS(stop_reason="pause_turn", content=[NS(type="server_tool_use", name="web_search")])
    done = NS(stop_reason="tool_use", content=[NS(type="tool_use", name="report_article", input=REPORT)])
    client = FakeClient([paused, done])
    article = find_article(client, "m", "high", "smart glasses thief")
    assert article.link == REPORT["url"] and article.title == REPORT["title"]
    assert len(client.calls) == 2 and client.calls[1][-1]["role"] == "assistant"


def test_raises_when_no_article_reported():
    nothing = NS(stop_reason="end_turn", content=[NS(type="text", text="No such story.")])
    with pytest.raises(RuntimeError, match="No such story"):
        find_article(FakeClient([nothing]), "m", "high", "made-up event")
