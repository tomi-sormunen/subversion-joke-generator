"""Turn news articles into subversion-of-expectations posts with Claude.

Two steps: a writer call drafts more candidates than needed, then an editor
call ranks them. Both see the posts you rated on the site, to learn your taste.
"""

from typing import Literal

import anthropic
from pydantic import BaseModel

from .news import Article
from .xcount import MAX_LENGTH, weighted_length

# Leave headroom under 280 so posts can be tweaked by hand before posting.
TARGET_LENGTH = 260
MAX_SHORTEN_ROUNDS = 3

WRITER_PROMPT = """\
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

EDITOR_PROMPT = """\
You are the comedy editor for an X account that posts "subversion of \
expectations" jokes: a deadpan anecdote whose final beat takes an absurd, dark, \
or literal-minded turn nobody saw coming.

Rank candidate posts from best to worst. Judge on, in order:
1. Surprise: does the last beat land somewhere unpredicted yet retroactively logical?
2. Economy: no wasted words, the punchline is the final beat.
3. Clarity: a reader who only skimmed the headline gets it instantly.
4. Target: punches at the powerful, the pompous, the absurd, or the narrator - \
not at victims.
Weigh the editor's past likes and dislikes heavily when they are given."""


class Post(BaseModel):
    kind: Literal["news", "freeform"]
    article_index: int | None  # index into the article list, null for freeform
    text: str
    angle: str  # one sentence: what the twist is and how it ties to the story


class PostSet(BaseModel):
    posts: list[Post]


class ShortenedPost(BaseModel):
    text: str


class Draft(BaseModel):
    text: str
    angle: str


class DraftSet(BaseModel):
    posts: list[Draft]


class RankedPost(BaseModel):
    index: int
    note: str  # one sentence on why it ranks here


class Ranking(BaseModel):
    ranking: list[RankedPost]  # best first, every candidate exactly once


class Feedback(BaseModel):
    liked: list[str]
    disliked: list[str]


def _feedback_block(feedback: Feedback) -> str:
    if not feedback.liked and not feedback.disliked:
        return ""
    parts = ["The editor rated earlier posts. Learn their taste from these."]
    if feedback.liked:
        parts.append("Liked:\n" + "\n".join(f"- {t}" for t in feedback.liked))
    if feedback.disliked:
        parts.append("Disliked:\n" + "\n".join(f"- {t}" for t in feedback.disliked))
    return "\n\n".join(parts) + "\n\n"


def _article_list(articles: list[Article]) -> str:
    return "\n".join(
        f"[{i}] ({a.source}, {a.published[:10]}) {a.title} - {a.summary}"
        for i, a in enumerate(articles)
    )


def _call(client: anthropic.Anthropic, model: str, effort: str, system: str, prompt: str, schema):
    response = client.beta.messages.parse(
        model=model,
        max_tokens=16000,
        system=system,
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
        result, _ = _call(client, model, effort, WRITER_PROMPT, prompt, ShortenedPost)
        text = result.text
    if weighted_length(text) > MAX_LENGTH:
        raise RuntimeError(f"Could not shorten post under {MAX_LENGTH}: {text!r}")
    return text


def write_candidates(
    client: anthropic.Anthropic,
    model: str,
    effort: str,
    articles: list[Article],
    news: int,
    freeform: int,
    feedback: Feedback,
) -> tuple[list[Post], str]:
    """Returns the candidate posts and the model that actually served the request."""
    prompt = (
        f"{_feedback_block(feedback)}"
        f"Today's articles:\n\n{_article_list(articles)}\n\n"
        f"Write {news} news-based posts, each on a different article (set article_index), "
        f"and {freeform} free-form posts (article_index null). Choose the stories with the "
        f"best comedic potential, not necessarily the biggest ones, and vary the tone and "
        f"setup across posts. Each post must be at most {TARGET_LENGTH} characters."
    )
    result, served_by = _call(client, model, effort, WRITER_PROMPT, prompt, PostSet)
    posts = result.posts
    _validate(posts, articles, news, freeform)
    for p in posts:
        p.text = _shorten(client, model, effort, p.text)
    return posts, served_by


def write_oneoff(
    client: anthropic.Anthropic,
    model: str,
    effort: str,
    article: Article,
    request: str,
    count: int,
    feedback: Feedback,
) -> tuple[list[Post], str]:
    """Several takes on one story, for a one-off request. Posts use article_index 0."""
    prompt = (
        f"{_feedback_block(feedback)}"
        f"The editor asked for a joke about: {request}\n\n"
        f"The story ({article.source}, {article.published or 'date unknown'}): {article.title}\n"
        f"{article.summary}\n\n"
        f"Write {count} different news-based posts about this story, each with a different "
        f"setup and twist. Each post must be at most {TARGET_LENGTH} characters."
    )
    result, served_by = _call(client, model, effort, WRITER_PROMPT, prompt, DraftSet)
    if len(result.posts) != count:
        raise RuntimeError(f"Expected {count} posts, got {len(result.posts)}")
    posts = [
        Post(kind="news", article_index=0, text=_shorten(client, model, effort, d.text), angle=d.angle)
        for d in result.posts
    ]
    return posts, served_by


def rank_candidates(
    client: anthropic.Anthropic,
    model: str,
    effort: str,
    posts: list[Post],
    articles: list[Article],
    feedback: Feedback,
) -> list[RankedPost]:
    """Returns every candidate's index, best first, with an editor's note."""
    listing = "\n\n".join(
        f"[{i}] {p.text}"
        + (f"\n(Story: {articles[p.article_index].title})" if p.article_index is not None else "")
        for i, p in enumerate(posts)
    )
    prompt = f"{_feedback_block(feedback)}Candidates:\n\n{listing}\n\nRank all {len(posts)} candidates."
    result, _ = _call(client, model, effort, EDITOR_PROMPT, prompt, Ranking)
    order = [r.index for r in result.ranking]
    if sorted(order) != list(range(len(posts))):
        raise RuntimeError(f"Ranking must list each candidate once, got {order}")
    return result.ranking


def pick(posts: list[Post], ranking: list[RankedPost], news: int, freeform: int) -> set[int]:
    """Take the highest-ranked posts that fill the news/freeform quota."""
    quota = {"news": news, "freeform": freeform}
    picked = set()
    for r in ranking:
        kind = posts[r.index].kind
        if quota[kind] > 0:
            quota[kind] -= 1
            picked.add(r.index)
    return picked
