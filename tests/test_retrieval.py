from pathlib import Path

from claimguard.retrieval.policy import STOPWORDS, load_rule_texts, tokens

ROOT = Path(__file__).parents[1]


def test_tokens_drop_stopwords_short_words_and_punctuation() -> None:
    assert tokens("The hotel's room, for 5200 rupees!") == ["hotel", "room", "5200", "rupees"]
    # tsquery operators can never reach the database: only [a-z0-9] survive
    assert tokens("a' | !b & (c) <-> drop;--") == ["drop"]
    assert not set(tokens("what is the rule for my cab")) & STOPWORDS


def test_tokens_are_unique_and_ordered() -> None:
    assert tokens("cab cab hotel cab hotel train") == ["cab", "hotel", "train"]


def test_every_rule_in_policy_markdown_has_text() -> None:
    sections = load_rule_texts(ROOT / "policies" / "reimbursement_policy_v1.md")
    assert sorted(sections) == [f"R{n:02d}" for n in range(16)]
    assert all(len(text) > 20 for text in sections.values())
