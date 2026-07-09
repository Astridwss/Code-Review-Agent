import os
import logging
from dotenv import load_dotenv
# 启动时自动寻找项目根目录下的 .env 文件并加载到系统环境变量中
load_dotenv() 

class Settings:
    """
    全局配置中心单例
    全系统所有需要读取环境变量的地方，都统一从这里拿。
    实现配置与业务逻辑的彻底解耦。
    """
    # ================== Git 平台配置 ==================
    GIT_PROVIDER = os.getenv("GIT_PROVIDER", "github")
    
    # GitHub 配置
    GITHUB_API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com")
    GITHUB_TOKENS = os.getenv("GITHUB_TOKENS", "")

    # GitLab 配置
    GITLAB_API_URL = os.getenv("GITLAB_API_URL", "https://gitlab.company.com/api/v4")
    GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "")

    # ================== postgres 数据库配置状态黑板持久化 ==================
    DATABASE_URI = os.getenv("DATABASE_URI", "postgresql://user:password@localhost:5432/agent_db")
    
    # ================== Redis 配置访问git令牌池 ==================
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    
    # ================== 大模型支持并发数 配置 ==================
    MAX_CONCURRENCY = os.getenv("MAX_CONCURRENCY", 5)

    # ================== LLM 配置 ==================
    TEXT_LLM_URL = os.getenv("TEXT_LLM_URL", "http://egw.jn.js.sgcc.com.cn/qwen3/32b/v1")
    TEXT_LLM_KEY = os.getenv("TEXT_LLM_KEY", "YOUR_SGCC_PROD_KEY")
    TEXT_MODEL_NAME = os.getenv("TEXT_MODEL_NAME", "Qwen3-32B")
    
# 实例化全局单例
settings = Settings()