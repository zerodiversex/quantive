import logging
from logging import LoggerAdapter
from pathlib import Path


class _RunIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "run_id"):
            record.run_id = "-"
        return True


def run_logger(log_dir: Path, run_id: str) -> LoggerAdapter:
    """Append one line per step to data/logs/quantive.log. The run id is on every line."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("quantive.run")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    path = str(log_dir / "quantive.log")
    if not any(getattr(handler, "quantive_path", None) == path for handler in logger.handlers):
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.quantive_path = path  # type: ignore[attr-defined]
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s run=%(run_id)s %(message)s")
        )
        handler.addFilter(_RunIdFilter())
        logger.addHandler(handler)
    return LoggerAdapter(logger, {"run_id": run_id})
