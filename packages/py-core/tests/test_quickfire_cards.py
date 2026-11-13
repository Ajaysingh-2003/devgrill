"""Quick Fire card rules (content/quickfire, ADR 026): one answer, a question, and a right answer
that can't be picked by its length alone."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from devgrill.domain.spec import QuickfireCardSpec, QuickfireFile


def card(
    slug: str = "c", answer: str = "a", texts: tuple[str, ...] = ("aaaa", "bbbb", "cccc")
) -> dict[str, Any]:
    return {
        "slug": slug,
        "kind": "log",
        "prompt": "What is wrong here?",
        "evidence": ["line one", "line two"],
        "options": [{"key": k, "text": t} for k, t in zip("abcd", texts, strict=False)],
        "answer": answer,
        "explanation": "Because the evidence says so, plainly.",
    }


def test_a_balanced_card_is_fine() -> None:
    QuickfireCardSpec.model_validate(card(texts=("x" * 40, "y" * 38, "z" * 44)))


def test_an_answer_that_stands_out_by_length_is_refused() -> None:
    with pytest.raises(ValidationError, match="much longer than every other option"):
        QuickfireCardSpec.model_validate(card(texts=("x" * 60, "y" * 40, "z" * 30)))
    # Up to 15% longer is fine.
    QuickfireCardSpec.model_validate(card(texts=("x" * 46, "y" * 40, "z" * 30)))


def test_a_deck_where_the_answer_is_usually_longest_is_refused() -> None:
    longest = [card(f"c{i}", texts=("x" * 44, "y" * 40, "z" * 40)) for i in range(3)]
    shortest = [card(f"d{i}", texts=("x" * 30, "y" * 40, "z" * 40)) for i in range(2)]
    with pytest.raises(ValidationError, match="longest option in 3 of 5"):
        QuickfireFile.model_validate({"cards": longest + shortest})
    QuickfireFile.model_validate(
        {"cards": longest[:2] + shortest + [card("e", texts=("x" * 40,) * 3)]}
    )


def test_the_basic_rules_still_hold() -> None:
    with pytest.raises(ValidationError, match="not one of the options"):
        QuickfireCardSpec.model_validate(card(answer="d"))
    with pytest.raises(ValidationError, match="end it with"):
        QuickfireCardSpec.model_validate({**card(), "prompt": "This is not a question."})
