"""
Structured logging for the Smart Service Desk platform.
Outputs to both console and rotating file handler.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-25s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """
    Return a named logger with console + rotating file handlers.

    Args:
        name: Logger name (typically __name__)
        level: Logging level

    Returns:
        Configured Logger instance
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger  # already configured

    logger.setLevel(level)

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(level)
    ch.setFormatter(formatter)

    logger.addHandler(ch)

    # Rotating file handler (10 MB, keep 5 backups)
    # If the log file cannot be opened on this machine, keep the app running
    # with console logging instead of failing at import time.
    try:
        fh = RotatingFileHandler(
            LOG_DIR / "platform.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        fh.setLevel(level)
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    except OSError:
        logger.warning("File logging unavailable; falling back to console-only logging.")

    logger.propagate = False

    return logger


# Module-level root logger
root_logger = get_logger("asset_intelligence")
