"""The production-shaped local stack (docs/runbooks/prod-local.md).

  uv run python scripts/prod_local.py up      build the drill images here, then the stack's;
                                              migrate, seed, start everything
  uv run python scripts/prod_local.py down    stop it (data is kept)
  uv run python scripts/prod_local.py e2e     run the browser e2e suite against it, then put it
                                              back as it was (its own database, devgrill_e2e)

Behind a TLS-intercepting proxy, the web image's build needs its root CA in
infra/docker/extra-ca.pem (infra/docker/README.md); without the file an empty one is used.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"
BASE = ["-f", "infra/compose/docker-compose.prod-local.yml"]
E2E = [*BASE, "-f", "infra/compose/docker-compose.prod-local.e2e.yml"]
CA = ROOT / "infra" / "docker" / "extra-ca.pem"
PLAYWRIGHT = ROOT / "node_modules" / ".pnpm"


def run(argv: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print("$", " ".join(argv), flush=True)
    result = subprocess.run(argv, cwd=cwd, env={**os.environ, **(env or {})}, check=False)  # noqa: S603
    if result.returncode != 0:
        sys.exit(result.returncode)


def compose(files: list[str], *args: str, env: dict[str, str] | None = None) -> None:
    env_file = ["--env-file", ".env"] if (ROOT / ".env").exists() else []
    run(["docker", "compose", *files, *env_file, *args], env=env)


def ensure_ca() -> None:
    """The build secret's file must exist; empty means "no extra CA" (CI, no proxy)."""
    if not CA.exists():
        CA.write_text("", encoding="utf-8")


def mock_github_id(login: str) -> str:
    """apps/web/e2e/mock-github.mjs: the same login always maps to the same numeric id."""
    value = 0
    for ch in login:
        value = (value * 31 + ord(ch)) % 1_000_000_007
    return str(value)


def playwright_cli() -> Path:
    found = sorted(PLAYWRIGHT.glob("playwright@*/node_modules/playwright/cli.js"))
    if not found:
        sys.exit("playwright isn't installed (pnpm install)")
    return found[-1]


def drill_images() -> None:
    """Every drill's images, built here on the host: the stack's worker only checks them."""
    run(["uv", "run", "python", "-m", "devgrill_content.cli", "build"])


def up() -> None:
    ensure_ca()
    drill_images()
    compose(BASE, "up", "-d", "--build", "--wait")
    print(
        "\nhttps://devgrill.localhost is up (trust Caddy's root once: docs/runbooks/prod-local.md)"
    )


def down() -> None:
    compose(BASE, "down")


def e2e() -> None:
    ensure_ca()
    env = {"E2E_TARGET": "prod-local", "E2E_ADMIN_GITHUB_IDS": mock_github_id("octo-admin")}
    drill_images()
    # The e2e database first (migrated and seeded from here), then the stack pointed at it.
    compose(BASE, "up", "-d", "--wait", "postgres", "valkey")
    run(["node", "e2e/prepare-db.mjs"], cwd=WEB, env=env)
    compose(E2E, "up", "-d", "--build", "--wait", "--force-recreate", env=env)
    try:
        run(["node", str(playwright_cli()), "test", *sys.argv[2:]], cwd=WEB, env=env)
    finally:
        # Back to the stack's own database and settings.
        compose(BASE, "up", "-d", "--wait", "--force-recreate")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["up", "down", "e2e"])
    args, _ = parser.parse_known_args()
    {"up": up, "down": down, "e2e": e2e}[args.command]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
