"""`uv run devgrill-api` starts the API with auto-reload in dev."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    reload = os.environ.get("DEVGRILL_ENV", "dev") == "dev"
    uvicorn.run(
        "devgrill_api.main:create_app",
        factory=True,
        host=os.environ.get("API_HOST", "127.0.0.1"),
        port=int(os.environ.get("API_PORT", "8000")),
        reload=reload,
        reload_dirs=["apps/api/src", "packages/py-core/src"] if reload else None,
        # Processes outside dev (reload needs one): a burst of page loads is served in parallel,
        # not queued behind one event loop (Phase 8 capacity test). State is shared through
        # Postgres and Valkey; nothing lives in one process that another needs.
        workers=None if reload else int(os.environ.get("API_WORKERS", "1")),
    )


if __name__ == "__main__":
    main()
