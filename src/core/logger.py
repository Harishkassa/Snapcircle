from src.core import *
from logging.handlers import RotatingFileHandler

LOG_DIR = Path(__file__).resolve().parent.parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

# Every log line: time, level, file and line, message
LOG_FORMAT = "%(asctime)s - %(levelname)s [%(filename)s:%(lineno)d] - %(message)s"


def setup_logging():
    """Sets up logging for the whole app: the console plus one file per level."""
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)   # lowest level here; each handler below keeps only its own

    # Clean existing handlers to prevent duplicate logs
    if logger.hasHandlers():
        logger.handlers.clear()

    formatter = logging.Formatter(LOG_FORMAT)

    # 1. Console (shown by docker logs)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(settings.LOG_LEVEL)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. Debug log file (DEBUG only)
    debug_handler = RotatingFileHandler(
        LOG_DIR / "debug.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3
    )
    debug_handler.setLevel(logging.DEBUG)
    debug_handler.addFilter(lambda record: record.levelno == logging.DEBUG)
    debug_handler.setFormatter(formatter)
    logger.addHandler(debug_handler)

    # 3. Info log file (INFO only)
    info_handler = RotatingFileHandler(
        LOG_DIR / "info.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3
    )
    info_handler.setLevel(logging.INFO)
    info_handler.addFilter(lambda record: record.levelno == logging.INFO)
    info_handler.setFormatter(formatter)
    logger.addHandler(info_handler)

    # 4. Warning log file (WARNING only)
    warning_handler = RotatingFileHandler(
        LOG_DIR / "warning.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3
    )
    warning_handler.setLevel(logging.WARNING)
    warning_handler.addFilter(lambda record: record.levelno == logging.WARNING)
    warning_handler.setFormatter(formatter)
    logger.addHandler(warning_handler)

    # 5. Error log file (ERROR and CRITICAL)
    error_handler = RotatingFileHandler(
        LOG_DIR / "error.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)   # no filter needed: this level lets ERROR and CRITICAL through
    error_handler.setFormatter(formatter)
    logger.addHandler(error_handler)

    logger.info("Centralized logging system initialized successfully.")
    return logger

