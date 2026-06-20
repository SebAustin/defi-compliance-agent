"""Console-script entrypoint. The FastAPI app lives in ``defi_agent.api.app``."""

from __future__ import annotations


def main() -> None:  # pragma: no cover
    """Run the API server (uvicorn)."""
    import uvicorn

    uvicorn.run("defi_agent.api.app:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":  # pragma: no cover
    main()
