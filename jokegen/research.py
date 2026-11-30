"""Find the news story behind a free-text request (a topic or an article URL)
using Claude's server-side web search and web fetch tools."""

import anthropic

from .news import Article

MAX_TURNS = 6  # each pause_turn continuation counts as one

RESEARCH_PROMPT = """\
You find the news story a comedy writer has in mind and brief them on it.

If the request contains a URL, fetch it and use that article. If the page can't \
be read (paywall, blocked), search for the same story from another outlet. \
Otherwise, search the news for the most relevant recent article on the topic.

Then call report_article exactly once. If no matching story exists, say so in \
plain text instead of calling the tool."""

REPORT_TOOL = {
    "name": "report_article",
    "description": "Report the article the joke will be based on.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "The article's headline."},
            "url": {"type": "string", "description": "The article's URL."},
            "source": {"type": "string", "description": "The outlet, e.g. 'BBC News'."},
            "published": {
                "type": "string",
                "description": "Publication date as YYYY-MM-DD, or empty if unknown.",
            },
            "summary": {
                "type": "string",
                "description": "150-250 word digest: what happened, who is involved, and the "
                "specific odd, ironic, or absurd details a comedy writer could use.",
            },
        },
        "required": ["title", "url", "source", "published", "summary"],
        "additionalProperties": False,
    },
}

TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3},
    REPORT_TOOL,
]


def find_article(client: anthropic.Anthropic, model: str, effort: str, request: str) -> Article:
    messages = [{"role": "user", "content": f"Request: {request}"}]
    for _ in range(MAX_TURNS):
        response = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=RESEARCH_PROMPT,
            messages=messages,
            tools=TOOLS,
            output_config={"effort": effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise RuntimeError(f"Model refused: {response.stop_details}")
        report = next(
            (b for b in response.content if b.type == "tool_use" and b.name == "report_article"),
            None,
        )
        if report is not None:
            found = report.input
            return Article(
                title=found["title"],
                summary=found["summary"],
                link=found["url"],
                source=found["source"],
                published=found["published"],
            )
        if response.stop_reason != "pause_turn":
            text = " ".join(b.text for b in response.content if b.type == "text")
            raise RuntimeError(f"No article found for {request!r}: {text}")
        messages.append({"role": "assistant", "content": response.content})
    raise RuntimeError(f"Research did not finish within {MAX_TURNS} turns")
