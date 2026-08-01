import logging
import sys
import io
from app.config import config


def setup_logger():
    """Set up the application logger."""
    log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)

    # Fix Windows console encoding
    if hasattr(sys.stdout, 'encoding') and sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

    logger = logging.getLogger('chat-platform-backend')
    logger.setLevel(log_level)

    # Remove existing handlers
    logger.handlers = []

    # Console handler with formatting
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)

    formatter = logging.Formatter(
        '[%(asctime)s] %(levelname)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    return logger


logger = setup_logger()