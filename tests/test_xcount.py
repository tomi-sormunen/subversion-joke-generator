from jokegen.xcount import weighted_length


def test_ascii_counts_one_per_char():
    assert weighted_length("hello world") == 11


def test_url_counts_as_23():
    assert weighted_length("see https://example.com/a/very/long/path?x=1") == 4 + 23


def test_cjk_and_emoji_count_two():
    assert weighted_length("日本") == 4
    assert weighted_length("😀") == 2


def test_typographic_punctuation_counts_one():
    assert weighted_length("—’") == 2  # em dash, right single quote
