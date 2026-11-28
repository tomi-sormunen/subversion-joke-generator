"""X (Twitter) weighted character counting.

Mirrors twitter-text config v3: code points in the ranges below weigh 1,
everything else (CJK, emoji, ...) weighs 2. URLs count as 23. Limit is 280.
Multi-code-point emoji (ZWJ sequences) are overcounted, which errs on the safe side.
https://github.com/twitter/twitter-text/blob/master/config/v3.json
"""

import re
import unicodedata

MAX_LENGTH = 280
URL_LENGTH = 23
_LIGHT_RANGES = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
_URL_RE = re.compile(r"https?://\S+")


def _char_weight(ch: str) -> int:
    cp = ord(ch)
    return 1 if any(lo <= cp <= hi for lo, hi in _LIGHT_RANGES) else 2


def weighted_length(text: str) -> int:
    text = unicodedata.normalize("NFC", text)
    urls = _URL_RE.findall(text)
    without_urls = _URL_RE.sub("", text)
    return sum(_char_weight(ch) for ch in without_urls) + URL_LENGTH * len(urls)
