postgres部署步骤：账号为 admin，密码为 admin，且名为 agent_db 的数据库在 5432 端口运行。
docker run --name cr-postgres \
  -e POSTGRES_USER=user \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=agent_db \
  -p 5432:5432 \
  -d postgres:15-alpine

Redis配置步骤：
docker run --name cr-redis \
  -p 6379:6379 \
  -d redis:7-alpine
