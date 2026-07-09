# 也就是我们之前写的 ThreadedConnectionPool 和 PostgresSaver

from psycopg2.pool import ThreadedConnectionPool
from langgraph.checkpoint.postgres import PostgresSaver
from core.config import settings

# 创建全局唯一的数据库连接池
connection_pool = ThreadedConnectionPool(
    minconn=5,           # 最小保持连接数
    maxconn=20,          # 最大连接数（根据并发量调整）
    # host="localhost",
    # port=5432,
    # database="agent_db", 
    # user="user",
    # password="password",
    dsn=settings.DATABASE_URI #可以分开定义host port、database、user、pw
)

# 暴露给外部编译图时使用的持久化器
def get_checkpointer():
    return PostgresSaver(conn=connection_pool)