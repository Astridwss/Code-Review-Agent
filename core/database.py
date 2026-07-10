# PostgresSavers关系型数据库，通过支持并发连接的连接池来对全局状态黑板持久化
import logging
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from core.config import config
from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

async def get_async_checkpointer():
    pool = AsyncConnectionPool(
        conninfo=config.DATABASE_URI,
        max_size=20
    )
    async with pool.connection() as conn:
        saver = AsyncPostgresSaver(conn=conn)
        await saver.setup()
        return saver