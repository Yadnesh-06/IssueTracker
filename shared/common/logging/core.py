
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone


request_id_ctx: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)


class JSONFormatter(logging.Formatter):
    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            )
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

        log_data = {
            "ts": timestamp,
            "level": record.levelname,
            "service": self.service_name,
            "request_id": request_id_ctx.get(),
            "event": record.getMessage(),
        }

        allowed_fields = (
            "method",
            "path",
            "status",
            "duration_ms",
            "issue_id",
        )

        for field in allowed_fields:
            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(log_data)



def configure_logging(
    service_name: str,
    level: int = logging.INFO,
) -> logging.Logger:
    formatter = JSONFormatter(service_name)

    def setup_logger(name: str) -> logging.Logger:
        target = logging.getLogger(name)

        target.setLevel(level)
        target.propagate = False

        target.handlers.clear()

        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)

        target.addHandler(handler)

        return target

    # Application logging
    logger = setup_logger(service_name)

    # Uvicorn runtime and access logging
    setup_logger("uvicorn")
    setup_logger("uvicorn.error")

    access_logger = logging.getLogger("uvicorn.access")
    access_logger.disabled = True

    return logger
