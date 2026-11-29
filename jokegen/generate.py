"""Turn news articles into subversion-of-expectations posts with Claude."""

from typing import Literal

import anthropic
from pydantic import BaseModel

from .news import Article
from .xcount import MAX_LENGTH, weighted_length

# Leave headroom under 280 so posts can be tweaked by hand before posting.
TARGET_LENGTH = 260
MAX_SHORTEN_ROUNDS = 3

SYSTEM_PROMPT = """\
You write "subversion of expectations" joke posts for X (Twitter).

The form: a short first-person (or close third-person) anecdote, told in present \
tense, deadpan. It sets up a confident, mundane, or heroic premise and then takes \
a sudden absurd, dark, or literal-minded turn, usually in the final sentence. \
The twist is stated flatly, never explained. No hashtags, no emoji, no "lol", \
no setup labels like "Me:". Lowercase-casual or plain sentence case are both fine.

Reference examples (do not reuse their premises):

1. "Confident in my ability to properly tennis, I take the court. I smile at my \
opponent. Serena does not return the gesture. She'd be prettier if she did, I \
think. She serves. The ball passes cleanly through my skull, killing me instantly."
   (Topical: a survey where many men claimed they could win a point off Serena \
Williams. The narrator embodies the delusion; reality answers with physics.)

2. "'Sweet dreams you piece of shit.' I try to snap the prison guard's neck but \
just make him look to the left very quickly."
   (Action-movie bravado undercut by literal incompetence.)

3. "so long suckers! I rev up my motorcycle and create a huge cloud of smoke. \
when the cloud dissipates im lying completely dead on the pavement."
   (Cool-exit trope, rug-pulled with a deadpan fatal outcome.)

What makes them work: the narrator is fully committed to a premise; the reader \
predicts the cliché ending; the last beat lands somewhere nobody predicted but \
that is retroactively logical. Economy matters - every word earns its place.

For news-based posts: pick a story with a clear comedic angle - an absurd detail, \
a hubristic person or institution, a trend taken one step too far, or a darkly \
funny imagined near-future consequence of today's news. The narrator can be a \
bystander, an official, a consumer, or a future person living with the fallout. \
Aim the joke at the powerful, the pompous, the absurd, or the narrator; don't \
make victims of tragedies the punchline. The post must make sense to someone \
who has only skimmed the headline.

For free-form posts: any everyday or genre premise (heists, dating, gym, office, \
fantasy quests, etc.)."""


class Post(BaseModel):
    kind: Literal["news", "freeform"]
    article_index: int | None  # index into the article list, null for freeform
    text: str
    angle: str  # one sentence: what the twist is and how it ties to the story


class PostSet(BaseModel):
    posts: list[Post]


class ShortenedPost(BaseModel):
    text: str


def _article_list(articles: list[Article]) -> str:
    return "\n".join(
        f"[{i}] ({a.source}, {a.published[:10]}) {a.title} - {a.summary}"
        for i, a in enumerate(articles)
    )


def _call(client: anthropic.Anthropic, model: str, effort: str, prompt: str, schema):
    response = client.beta.messages.parse(
        model=model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
        output_config={"effort": effort},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Model refused: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Model hit max_tokens before finishing.")
    return response.parsed_output, response.model


def _validate(posts: list[Post], articles: list[Article], news: int, freeform: int):
    kinds = [p.kind for p in posts]
    if kinds.count("news") != news or kinds.count("freeform") != freeform:
        raise RuntimeError(f"Expected {news} news + {freeform} freeform posts, got {kinds}")
    indices = [p.article_index for p in posts if p.kind == "news"]
    if len(set(indices)) != len(indices):
        raise RuntimeError(f"News posts must use different stories, got {indices}")
    for p in posts:
        if p.kind == "news" and (p.article_index is None or not 0 <= p.article_index < len(articles)):
            raise RuntimeError(f"Invalid article_index {p.article_index}")
        if p.kind == "freeform" and p.article_index is not None:
            raise RuntimeError("Freeform posts must have article_index null")


def _shorten(client, model: str, effort: str, text: str) -> str:
    for _ in range(MAX_SHORTEN_ROUNDS):
        length = weighted_length(text)
        if length <= MAX_LENGTH:
            return text
        prompt = (
            f"This post is {length} characters; X allows {MAX_LENGTH}. Rewrite it to at "
            f"most {TARGET_LENGTH} characters, keeping the setup, voice, and the exact "
            f"punchline beat. Cut words, not the joke.\n\n{text}"
        )
        result, _ = _call(client, model, effort, prompt, ShortenedPost)
        text = result.text
    if weighted_length(text) > MAX_LENGTH:
        raise RuntimeError(f"Could not shorten post under {MAX_LENGTH}: {text!r}")
    return text


def generate_posts(
    client: anthropic.Anthropic,
    model: str,
    effort: str,
    articles: list[Article],
    news: int,
    freeform: int,
) -> tuple[list[Post], str]:
    """Returns the posts and the model that actually served the request."""
    prompt = (
        f"Today's articles:\n\n{_article_list(articles)}\n\n"
        f"Write {news} news-based posts, each on a different article (set article_index), "
        f"and {freeform} free-form posts (article_index null). Choose the stories with the "
        f"best comedic potential, not necessarily the biggest ones, and vary the tone and "
        f"setup across posts. Each post must be at most {TARGET_LENGTH} characters."
    )
    result, served_by = _call(client, model, effort, prompt, PostSet)
    posts = result.posts
    _validate(posts, articles, news, freeform)
    for p in posts:
        p.text = _shorten(client, model, effort, p.text)
    return posts, served_by
