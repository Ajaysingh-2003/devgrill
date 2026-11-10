"""`content/base-apps/<slug>/base-app.yaml`: the services a base app is made of (ADR 012)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from devgrill.domain.spec import RelPath, ServiceName, Slug


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _absolute_path(value: str) -> str:
    if not re.fullmatch(r"/[A-Za-z0-9_./-]{1,200}", value) or ".." in value.split("/"):
        raise ValueError(f"{value!r} is not an absolute container path")
    return value


ContainerPath = Annotated[str, AfterValidator(_absolute_path)]

#: The capabilities a sandbox service may ask for (Phase 8 hardening). Every container starts
#: with none; these are the ones images that start as root and then switch user need (the
#: Postgres and Valkey entrypoints chown their data and drop to their own user). Anything
#: that reaches the kernel or the network stack (SYS_ADMIN, NET_ADMIN, NET_RAW, SYS_PTRACE,
#: MKNOD...) can't be asked for at all.
Capability = Literal["CHOWN", "DAC_OVERRIDE", "FOWNER", "SETGID", "SETUID"]


class SourceSpec(_Strict):
    """A patchable service: its build folder is a git repo in the shell (/workspace/<service>);
    deploying copies `paths` from there to `dest` and restarts the service."""

    dest: ContainerPath
    paths: list[RelPath] = Field(min_length=1)
    #: KEY=value file in the repo; `env` faults on this service edit it (config-as-code).
    config_file: RelPath | None = None


class SqlSpec(_Strict):
    user: str = Field(pattern=r"^[a-z_][a-z0-9_]{0,30}$")
    database: str = Field(pattern=r"^[a-z_][a-z0-9_]{0,30}$")
    #: A read-only role (pg_read_all_stats) for the verifier, the Database panel and its console.
    readonly_user: str = Field(default="verifier", pattern=r"^[a-z_][a-z0-9_]{0,30}$")
    readonly_password: str = Field(default="verifier", max_length=64)
    port: int = 5432


class ToxiproxySpec(_Strict):
    admin_port: int = Field(ge=1, le=65535, default=8474)


class ServiceSpec(_Strict):
    image: str | None = Field(default=None, max_length=200)
    build: RelPath | None = None
    #: Runs the image built for another service (a replica needs its primary's exact data).
    image_from: ServiceName | None = None
    env: dict[str, str] = Field(default_factory=dict)
    command: list[str] | None = None
    #: Files copied into the container before it starts: {container path: base-app path}.
    files: dict[ContainerPath, RelPath] = Field(default_factory=dict)
    #: Extra DNS names on the sandbox network (the datastores are reached through toxiproxy).
    aliases: list[ServiceName] = Field(default_factory=list)
    source: SourceSpec | None = None
    #: This service runs SQL scripts (data faults) with psql.
    sql: SqlSpec | None = None
    #: This service is the Toxiproxy (toxic faults, chaos steps).
    toxiproxy: ToxiproxySpec | None = None
    #: This service is the Redis-protocol cache (chaos steps: del_key, flush_cache).
    cache: bool = False
    #: The player's shell. Exactly one service has it.
    shell: bool = False
    #: Streamed to the workspace's Logs panel (exporters and the shell are noise there).
    logs: bool = True
    #: The HTTP port the app serves (the load target) and its metrics path.
    port: int | None = Field(default=None, ge=1, le=65535)
    metrics: str | None = Field(default=None, pattern=r"^/[A-Za-z0-9_/-]*$")
    #: Exporters and workers: metrics served on this port at /metrics.
    metrics_port: int | None = Field(default=None, ge=1, le=65535)
    healthcheck: list[str] | None = None
    depends_on: list[ServiceName] = Field(default_factory=list)
    cpus: float = Field(gt=0, le=8, default=0.5)
    memory_mb: int = Field(ge=32, le=8192, default=256)
    #: Started only in scenarios that ask for it (`services:` in scenario.yaml), e.g. a read
    #: replica: every other sandbox of the app boots without it.
    optional: bool = False
    #: Linux capabilities it keeps; all others are dropped (default: none at all).
    caps: list[Capability] = Field(default_factory=list)
    #: A read-only root filesystem. Only the `writable` paths (in-memory, size in MiB) and the
    #: image's declared volumes can be written, so filling them ends in "no space left".
    read_only: bool = False
    writable: dict[ContainerPath, int] = Field(default_factory=dict)
    #: What it may write to its own filesystem layer (a writable root) before the sandbox is
    #: stopped. Docker Desktop can't cap a layer, so the monitor measures it (Phase 8).
    disk_mb: int = Field(ge=16, le=4096, default=256)

    @model_validator(mode="after")
    def _image_or_build(self) -> ServiceSpec:
        if sum(bool(x) for x in (self.image, self.build, self.image_from)) != 1:
            raise ValueError("a service has exactly one of: image, build, image_from")
        if self.source and not self.build:
            raise ValueError("a patchable service (source) must be built from a folder")
        if self.writable and not self.read_only:
            raise ValueError("writable paths are for read-only services")
        if any(not 1 <= mb <= 1024 for mb in self.writable.values()):
            raise ValueError("a writable path is 1 to 1024 MiB")
        if self.read_only and (self.files or self.source):
            # Docker refuses to copy into a read-only container before it starts, and a
            # deploy's new code would vanish with the in-memory filesystem on restart.
            raise ValueError("a read-only service can't have files or be patchable")
        return self

    @property
    def scrape_path(self) -> str | None:
        """Where its Prometheus metrics are, as host:port/path relative to the service name."""
        if self.port and self.metrics:
            return f"{self.port}{self.metrics}"
        if self.metrics_port:
            return f"{self.metrics_port}/metrics"
        return None


class MetricDef(_Strict):
    """A named metric computed from scrapes.

    - gauge: the summed value of `metric` (matching labels) in the latest scrape.
    - rate: per-second increase of a counter between two scrapes.
    - ratio: rate of `metric` matching `labels` / rate of `metric` (all label values).
    - quantile: `q` quantile of a histogram's observations between two scrapes.
    """

    type: Literal["gauge", "rate", "ratio", "quantile"]
    job: ServiceName
    metric: str = Field(pattern=r"^[a-zA-Z_:][a-zA-Z0-9_:]*$")
    labels: dict[str, str] = Field(default_factory=dict)
    q: float | None = Field(default=None, gt=0, lt=1)
    scale: float = 1.0

    @model_validator(mode="after")
    def _shape(self) -> MetricDef:
        if (self.type == "quantile") != (self.q is not None):
            raise ValueError("q is required for quantile metrics and only for them")
        for pattern in self.labels.values():
            re.compile(pattern)
        return self


class SloSpec(_Strict):
    p99_latency_ms: float = Field(gt=0)
    error_rate: float = Field(ge=0, le=1)


class LoadSpec(_Strict):
    script: RelPath
    target: str = Field(pattern=r"^http://[a-z][a-z0-9-]*:\d+$")


class BaseAppSpec(_Strict):
    schema_: Literal["devgrill/base-app@1"] = Field(alias="schema")
    slug: Slug
    name: str = Field(max_length=60)
    version: int = Field(ge=1)
    services: dict[ServiceName, ServiceSpec]
    slo: SloSpec
    load: LoadSpec
    metrics: dict[str, MetricDef] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _references_resolve(self) -> BaseAppSpec:
        for name, service in self.services.items():
            for dep in service.depends_on:
                if dep not in self.services:
                    raise ValueError(f"{name} depends on unknown service {dep}")
                if self.services[dep].optional and not service.optional:
                    raise ValueError(f"{name} depends on optional service {dep}")
        for name, service in self.services.items():
            source = self.services.get(service.image_from or "")
            if service.image_from and (source is None or not source.build):
                raise ValueError(f"{name}: image_from must name a service built from a folder")
        if any(s.optional and (s.shell or s.source) for s in self.services.values()):
            raise ValueError("the shell and patchable services can't be optional")
        shells = [n for n, s in self.services.items() if s.shell]
        if len(shells) != 1:
            raise ValueError("a base app needs exactly one shell service (the player's terminal)")
        for key, metric in self.metrics.items():
            job = self.services.get(metric.job)
            if job is None or job.scrape_path is None:
                raise ValueError(f"metric {key}: job {metric.job} is not a scraped service")
        self.ordered()  # raises on a dependency cycle
        return self

    def for_scenario(self, selected: list[str]) -> BaseAppSpec:
        """The app as one scenario runs it: the optional services it selected, no others, and
        only the metrics of services that run."""
        for name in selected:
            if name not in self.services or not self.services[name].optional:
                raise ValueError(f"{name!r} is not an optional service of {self.slug}")
        services = {n: s for n, s in self.services.items() if not s.optional or n in selected}
        metrics = {k: m for k, m in self.metrics.items() if m.job in services}
        return self.model_copy(update={"services": services, "metrics": metrics})

    @property
    def shell_service(self) -> str:
        return next(n for n, s in self.services.items() if s.shell)

    @property
    def toxiproxy_service(self) -> str | None:
        return next((n for n, s in self.services.items() if s.toxiproxy), None)

    @property
    def cache_service(self) -> str | None:
        return next((n for n, s in self.services.items() if s.cache), None)

    @property
    def sql_service(self) -> str | None:
        return next((n for n, s in self.services.items() if s.sql), None)

    @property
    def patchable_services(self) -> list[str]:
        return [n for n, s in self.services.items() if s.source]

    def readonly_dsn(self) -> str | None:
        name = self.sql_service
        if name is None:
            return None
        sql = self.services[name].sql
        assert sql is not None
        return f"postgresql://{sql.readonly_user}:{sql.readonly_password}@{name}:{sql.port}/{sql.database}"

    def image_for(self, service: str) -> str:
        spec = self.services[service]
        if spec.image_from:
            return self.image_for(spec.image_from)
        return spec.image or f"devgrill/{self.slug}-{service}:{self.version}"

    def ordered(self) -> list[str]:
        """Services in dependency order (stable topological sort)."""
        done: list[str] = []
        remaining = dict(self.services)
        while remaining:
            ready = [n for n, s in remaining.items() if all(d in done for d in s.depends_on)]
            if not ready:
                raise ValueError("dependency cycle between services")
            done.extend(ready)
            for n in ready:
                remaining.pop(n)
        return done


def load_base_app(content_root: Path, slug: str) -> tuple[Path, BaseAppSpec]:
    folder = content_root / "base-apps" / slug
    path = folder / "base-app.yaml"
    spec = BaseAppSpec.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    if spec.slug != slug:
        raise ValueError(f"{path}: slug {spec.slug!r} does not match folder {slug!r}")
    for name, service in spec.services.items():
        for rel in [*service.files.values(), *([service.build] if service.build else [])]:
            if not (folder / rel).exists():
                raise ValueError(f"{path}: {name} refers to missing {rel}")
    if not (folder / spec.load.script).is_file():
        raise ValueError(f"{path}: load script {spec.load.script} is missing")
    return folder, spec
