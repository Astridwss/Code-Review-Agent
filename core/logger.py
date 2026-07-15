# app/core/logger.py
import logging
import sys
from loguru import logger
from core.config import settings

class InterceptHandler(logging.Handler):
    """
    拦截器是一个"日志中转站"：标准库的 logging 产生日志 → InterceptHandler emit()拦截 → 转手给 loguru 统一格式化输出。堆栈寻址确保日志定位到真正的业务代码位置，而不是 logging 库内部。
    """
    def emit(self, record):
        # 1. 动态获取对应的 loguru 日志级别
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # 2. 寻找调用日志的代码具体是哪一行，保证日志定位准确
        frame, depth = logging.currentframe(), 2
        while frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back #堆栈寻址 
            depth += 1

        # 3. 将拦截到的日志，转交给 Loguru 输出
        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())

def setup_logger():
    """
    系统启动时调用的日志初始化配置。
    """
    # 1. 拦截标准库日志，接管全局
    logging.root.handlers = [InterceptHandler()]
    logging.root.setLevel(logging.INFO)
    
    # 2. 将常见的第三方库的 logger 全部挂载到我们的拦截器上
    for name in ["uvicorn", "uvicorn.access", "fastapi", "httpx"]:
        logging.getLogger(name).handlers = [InterceptHandler()]
        logging.getLogger(name).propagate = False

    # 3. 清除 Loguru 默认的简陋配置
    logger.remove()

    # 4. 自定义终端输出格式 (极其炫酷、带颜色、对齐)
    terminal_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )
    
    logger.add(
        sys.stdout, 
        format=terminal_format, 
        level="INFO",
        colorize=True
    )

    # 5. 配置文件输出 (按级别分离，按时间和大小滚动)
    logger.add(
        "logs/app_info.log",
        rotation="00:00",      # 每天午夜自动创建一个新文件
        retention="14 days",   # 最多保留14天的日志
        compression="zip",     # 历史日志自动压缩打包
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="INFO",
        encoding="utf-8"
    )
    
    logger.add(
        "logs/app_error.log",
        rotation="50 MB",      # 文件超过 50MB 自动切割
        retention="30 days",   # 错误日志保留久一点
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="WARNING",
        encoding="utf-8"
    )
    
    logger.info("✅ 全局日志基建中心 (Loguru) 初始化完成！")
