"""The daily maintenance run's results survive Temporal's payload round trip. A result typed
`dict[str, object]` encoded fine but could never be decoded, so every retention sweep failed
inside the workflow (found in the nightly e2e logs, November 2026)."""

from typing import get_type_hints

from temporalio.converter import DataConverter

from devgrill.infra.privacy import Swept
from devgrill_worker.maintenance import MaintenanceActivities, MaintenanceResult


async def test_the_sweep_result_decodes_as_the_workflow_reads_it() -> None:
    swept = Swept(guest_attempts=2, event_partitions=["attempt_events_p2025_10"]).as_dict()
    hint = get_type_hints(MaintenanceActivities.retention_sweep)["return"]
    converter = DataConverter.default
    payloads = await converter.encode([swept])
    assert await converter.decode(payloads, [hint]) == [swept]


async def test_the_workflow_result_decodes() -> None:
    result = MaintenanceResult(
        partitions_made=["attempt_events_p2026_12"],
        swept=Swept(event_partitions=["attempt_events_p2025_10"]).as_dict(),
    )
    converter = DataConverter.default
    payloads = await converter.encode([result])
    assert await converter.decode(payloads, [MaintenanceResult]) == [result]
