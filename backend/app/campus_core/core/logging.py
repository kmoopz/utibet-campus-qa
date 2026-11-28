"""应用日志配置。"""

import logging
from typing import Optional

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_initialized = False


def setup_logging(level: int = logging.INFO) -> None:
    """初始化全局日志配置，仅首次调用生效。"""
    global _initialized
    if _initialized:
        return
    logging.basicConfig(level=level, format=_LOG_FORMAT, datefmt=_DATE_FORMAT)
    _initialized = True


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取 logger；首次调用时自动完成日志配置。"""
    setup_logging()
    return logging.getLogger(name)
