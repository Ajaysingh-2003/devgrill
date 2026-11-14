"""Real outages (9D, ADR 027): what a player is told before and after, and who may open one.

Shared by the briefing, starting an attempt, the debrief, profiles and the modal's router.
"""

from __future__ import annotations

from typing import Any

from devgrill.domain import real_outages as rules
from devgrill.domain.enums import Role
from devgrill.domain.spec import RealOutageSpec
from devgrill.infra.models import Scenario
from devgrill.infra.repositories import outages as repo
from devgrill_api.deps import CurrentUser
from devgrill_api.schemas import RealOutageIntroOut, RealOutageRevealOut, RealOutageSourceOut

#: The content console may open any real outage (to read and test it).
CONSOLE_ROLES = frozenset({Role.AUTHOR.value, Role.REVIEWER.value, Role.ADMIN.value})


def intro(spec: RealOutageSpec) -> RealOutageIntroOut:
    return RealOutageIntroOut(
        name=rules.name(spec.company, spec.anonymous_name, anonymized=spec.anonymized),
        occurred_on=spec.occurred_on,
        symptom=spec.symptom,
        disclaimer=rules.disclaimer(spec.company, anonymized=spec.anonymized),
    )


def reveal(spec: RealOutageSpec) -> RealOutageRevealOut:
    return RealOutageRevealOut(
        **intro(spec).model_dump(),
        retelling=spec.retelling,
        timeline=list(spec.timeline),
        they_changed=spec.they_changed,
        sources=[]
        if spec.anonymized
        else [RealOutageSourceOut(title=s.title, url=s.url) for s in spec.sources],
    )


async def visible(session: Any, scenario: Scenario, user: CurrentUser | None) -> bool:
    """Whether the caller may open this scenario's briefing or start it: any listed drill, and
    a real outage once it has been shown to them."""
    if not scenario.real_outage:
        return True
    if user is None:
        return False
    if CONSOLE_ROLES & set(user.profile.roles):
        return True
    return await repo.delivered(session, user.id, scenario.id)


def spec_of(version_spec: dict[str, Any]) -> RealOutageSpec | None:
    raw = version_spec.get("real_outage")
    return RealOutageSpec.model_validate(raw) if raw else None
