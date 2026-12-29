# Docker 运行手册

## 启停命令

启动 Docker Desktop，在含 [compose.yaml](../../compose.yaml) 的项目目录中执行以下命令。

```sh
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
```

[小镇首页](http://127.0.0.1:8080/)与[接口文档](http://127.0.0.1:8080/docs)使用同一个本机端口。首次启动需要获取镜像与构建依赖。端口冲突时，在根目录的 `.env` 中指定 `TOWN_HTTP_PORT`。演示账号和模型设置见 [README](../../README.md)。

```sh
docker compose stop
docker compose up -d --wait
```

上面两条命令分别停止和恢复服务。修改代码后再加 `--build`。已安装 npm 的电脑也可以使用 `npm start`、`npm run status` 和 `npm stop`。日常停机保留具名卷，切勿在有用数据的环境使用删除卷的参数。

## 容器与启动顺序

| 服务 | 职责 | 启动依赖 |
| --- | --- | --- |
| postgres | PostgreSQL 16。初始化脚本只在首次启动时创建必要密钥 | 保留现有数据库卷与密钥卷 |
| redis | 公共报表缓存，可回源 PostgreSQL | PostgreSQL 就绪 |
| rabbitmq | 两条持久化消息队列，使用精简镜像和 AMQP 端口检查 | PostgreSQL 就绪 |
| worker | 执行 Alembic 迁移和必要的初始化，再启动消息发布、命令消费、后台任务消费和周期调度 | PostgreSQL、RabbitMQ 就绪 |
| api | FastAPI 提供静态资源、HTTP 接口和 WebSocket，默认绑定本机 8080 | Worker 就绪、Redis 已启动 |

API 和 Worker 共用 `mist-river-town:local` 镜像。只需要一次应用构建，前端使用多阶段构建，Node.js 不作为运行服务。服务名和容器名可能因 Compose 项目名变化，命令中使用表中的服务名。

原有数据库、消息队列和密钥分别使用 `town-postgres`、`town-rabbit` 和 `runtime-secrets` 卷。密钥丢失后无法直接解密已保存的模型配置。自动迁移与账号初始化不会覆盖已存在的账户密码。不要并行启动两个使用同一数据库卷的 PostgreSQL 容器。

## 检查服务

```sh
docker compose logs --tail 30 api worker
docker compose exec -T -w /app/backend api alembic check
docker compose exec -T rabbitmq rabbitmqctl -q list_queues name messages_ready messages_unacknowledged consumers
curl -fsS http://127.0.0.1:8080/api/health/ready
```

默认两个队列各有一个消费者。就绪端点中的 `worker.running` 反映业务写入租约，`seq` 是已提交序号，`read_model_seq` 是 API 已应用的序号。短暂偏差可发生在提交与推送之间。业务操作出现 504 时保留原请求编号，避免创建重复订单。

外部模型可选，配置示例见 [环境模板](../../.env.example)。本机示例使用简易账号，服务只向环回地址发布端口。部署到其他环境前应调整账号与访问策略。

## 开发与验证

常规部署只要求 Docker 和 Compose。开发时可用 Python 3.12 和 Node.js 22 执行以下检查。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
npm ci --prefix frontend
npm run lint
npm run build
npm run test:coverage
npm run docs:check
```

测试默认使用临时 SQLite。浏览器回归可能写入挂单、信件并改变一名测试用户的密码，需指向隔离实例。详细步骤见 [Docker 集成验证](docker-verification.md)。
