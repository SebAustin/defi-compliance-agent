"""Console-script entrypoint. The FastAPI app lives in ``defi_agent.api.app``."""

from __future__ import annotations


def main() -> None:  # pragma: no cover
    """Run the API server (uvicorn)."""
    import uvicorn

    from defi_agent.api.app import create_app

    uvicorn.run(create_app(), host="127.0.0.1", port=8000)


if __name__ == "__main__":  # pragma: no cover
    main()
