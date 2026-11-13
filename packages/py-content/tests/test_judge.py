"""How `devgrill-content test --approaches` judges an approach's verify result."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from devgrill.domain.spec import ApproachSpec
from devgrill_content.scenario_test import judge


def approach(**fields: Any) -> ApproachSpec:
    return ApproachSpec.model_validate(
        {
            "schema": "devgrill/approach@1",
            "key": "k",
            "name": "An approach",
            "idea": "Do the thing.",
            "steps": [{"run": "true", "service": "tools"}],
            **fields,
        }
    )


def test_full_passes_everything() -> None:
    spec = approach(outcome="full")
    assert judge(spec, set()) and not judge(spec, {"correctness"})


def test_partial_fails_exactly_what_it_declares() -> None:
    spec = approach(outcome="partial", fails_probes=["steady-traffic"])
    assert judge(spec, {"steady-traffic"})
    assert not judge(spec, set())
    assert not judge(spec, {"steady-traffic", "correctness"})


def test_partial_may_also_fail_what_depends_on_the_run() -> None:
    spec = approach(
        outcome="partial", fails_probes=["steady-traffic"], may_fail_probes=["correctness"]
    )
    assert judge(spec, {"steady-traffic"})
    assert judge(spec, {"steady-traffic", "correctness"})
    # Still not: missing the declared failure, or failing something else.
    assert not judge(spec, {"correctness"})
    assert not judge(spec, {"steady-traffic", "budget"})


def test_may_fail_is_for_partial_approaches_and_is_disjoint() -> None:
    with pytest.raises(ValidationError, match="only a partial approach"):
        approach(outcome="full", may_fail_probes=["correctness"])
    with pytest.raises(ValidationError, match="not both"):
        approach(outcome="partial", fails_probes=["a"], may_fail_probes=["a"])


def test_fails_needs_at_least_its_probes() -> None:
    spec = approach(outcome="fails", fails_probes=["correctness"])
    assert judge(spec, {"correctness", "budget"}) and not judge(spec, {"budget"})
