import os
import redis
import logging
from typing import List
from core.config import settings
logger = logging.getLogger(__name__)

class TokenPoolManager:
    """
    分布式 Token 令牌池管理器
    用于在高并发场景下，通过 Redis 实现多个 Token 的均匀轮询 (Round-Robin)，完美绕过单 Token API 限流。
    """
    def __init__(self):
        # 1. 初始化 Redis 连接 (生产环境中 Redis URL 放在 .env 中). decode_responses=True 会自动将 Redis 返回的 byte 转为 str
        self.redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        
        # 2. 加载token
        if settings.GIT_PROVIDER == "github":
            self.tokens = [t.strip() for t in settings.GITHUB_TOKENS.split(",") if t.strip()]
        
        else:
            self.tokens = [t.strip() for t in settings.GITLAB_TOKEN.split(",") if t.strip()]
        
        # 3. 定义 Redis 中用于计数的原子 Key
        self.counter_key = "agent:github_token_counter" #楼层的房门号
        
        if not self.tokens:
            logger.warning("未配置 GITHUB_TOKENS，令牌池为空，API 请求可能会失败！")
        else:
            logger.info(f"成功初始化令牌池，共计 {len(self.tokens)} 个 Token。")


    def get_next_token(self) -> str:
        """
        核心逻辑：获取下一个可用的 Token (基于 Redis 的严格轮询)
        """
        if not self.tokens:
            return ""

        try:
            # 【绝杀点：Redis 的 INCR 是单线程原子操作】
            # 无论你有多少个 FastAPI 进程同时调这个函数，Redis 都会排队给它们返回绝对不重复的递增数字 (1, 2, 3...)
            current_count = self.redis_client.incr(self.counter_key) #给房门号里的东西加+1
            
            # 【核心算法：取模运算】
            # 假设有 5 个 Token，current_count 分别为 1,2,3,4,5,6...
            # 取模后的 token_index 就会永远是 1, 2, 3, 4, 0, 1, 2... 完美实现绝对均匀的轮询
            token_index = current_count % len(self.tokens)
            
            return self.tokens[token_index]
            
        except redis.RedisError as e:
            # 防御性编程：如果 Redis 突然宕机，降级为一直使用第一个 Token，保证系统不直接崩溃
            logger.error(f"Redis 连接异常，令牌池降级使用默认 Token。报错: {e}")
            return self.tokens[0]

# 实例化为全局单例，供 Services 层直接导入使用
token_manager = TokenPoolManager()