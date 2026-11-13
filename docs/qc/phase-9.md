# Phase 9 QC report: growth features, launch-ready locally (M3)

Plan: PLAN Phase 9. Built in waves; this report grows with each one.

## Wave 9A: plans without billing (PLAN task 5)

Branch `phase-9a`. Decision: ADR 025.

| What | Where |
|---|---|
| A public plans page: Free and Pro side by side, read from the enforced limits; says plainly that Pro isn't for sale yet | `/plans`, `GET /v1/plans` |
| Settings, Your plan: each allowance with what's used and when it resets, and a grant's last day | `/settings#plan`, `GET /v1/me/plan` |
| A quiet "What Pro includes" link at each refusal Pro lifts, after the free alternative and never inside a live incident | `upgrade_helps` in `devgrill.domain.entitlements`; `upgrade` on problems, the play check and refused reviews; `components/upgrade-link.tsx` |
| Admins give Pro to one user (Users) or up to 50 handles at once (Plans), until a day or open-ended, with a reason; every change is audited; expired grants read as free | `PUT /v1/admin/users/{id}/plan`, `POST /v1/admin/plans/grants`, `GET /v1/admin/plans`; `/admin/plans`; migration 0011 |

### Checks

| Check | Result |
|---|---|
| Domain: Pro is suggested only for the free plan and only where Pro's limits are really bigger | `packages/py-core/tests/test_entitlements.py` |
| API: plans data equals the enforced limits; allowances and resets; grant, take back, expiry, date limits, bulk with unknown handles, admin-only, audit entries; `upgrade` present only where it applies | `apps/api/tests/test_plans.py`, `test_attempts.py` |
| Browser: plans page; a free player sees the free alternative first, then the plans link; an admin grants a group Pro and the drill opens for them | `apps/web/e2e/plans.spec.ts` |
| WCAG 2.2 AA (axe, both themes): `/plans`, `/settings`, `/admin/plans` | `e2e/a11y.spec.ts`, `e2e/a11y-signed-in.spec.ts` |

### Gate item it feeds

"Entitlement limits enforced and tested (quota reached → honest UI, no 500s)": the refusals were
enforced and tested in Phase 3. 9A adds the honest UI around them: which limit, when it resets,
what to do now. The 3× capacity queue test is still to do (wave 9I).

### Open

- Prices stay with Track H; `ON_SALE` in `apps/api/src/devgrill_api/routers/plans.py` flips the
  page's copy when billing exists.
- Granting Pro to a whole cohort, and the `team` plan, come with cohorts (9C).
