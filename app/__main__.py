"""Entry point: ``python -m app`` serves the app on the configured host and port."""

from __future__ import annotations

import logging
import sys

import uvicorn

from app.config import ConfigError, load_settings

CONFIG_ERROR_EXIT = 2
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


# At DEBUG these write every WebSocket frame they send or receive to the log, and a frame carries
# the transcript. They are kept at INFO or above whatever BOLDIARY_LOG_LEVEL says.
FRAME_LOGGERS = ("uvicorn.error", "websockets")


def configure_logging(level_name: str) -> None:
    level = logging.getLevelNamesMapping()[level_name]
    logging.basicConfig(level=level, format=LOG_FORMAT)
    for name in FRAME_LOGGERS:
        logging.getLogger(name).setLevel(max(level, logging.INFO))


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return CONFIG_ERROR_EXIT
    configure_logging(settings.log_level)
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        # The legacy implementation waits up to 10 s per step for a peer that does not answer the
        # close handshake after an oversized frame, and holds a session slot meanwhile.
        ws="websockets-sansio",
        ws_per_message_deflate=False,
        ws_max_size=65536,
        limit_concurrency=50,
        log_config=None,
        access_log=False,
        server_header=False,
        timeout_graceful_shutdown=8,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
