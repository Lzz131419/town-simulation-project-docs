# v3 部署与运行说明

日期：2026-12-15。本文汇总 v3 的部署注意事项，来源是实际验证结果与 [verification.md](verification.md) 的“尚未解决或未验证”清单。

## 运行模式

- **嵌入式（默认）**：模拟宿主运行在 API 进程内，只开一个 API worker（`TOWN_SIM_MODE=embedded`）。
- **独立模拟 + 多 worker**：先运行 `python -m app.sim`（模拟宿主唯一写者，通过数据库租约保证唯一），API 再以多个 worker 启动（`TOWN_SIM_MODE=external`），见 `npm run start:split`。

## 多 worker 部署的限制

- 在线状态以世界中的“离开”标记为准，信件每分钟补拉；但**同一玩家在两个 worker 上各开一个页面时，关掉其中一个仍会让分身接管**。
- 多 worker 部署建议开启**会话粘滞（session stickiness）**，把同一会话固定到同一 worker，避免双页面与推送的竞态。

## 演示账号与密码

- 首次安装时六个演示账号的密码与用户名相同（如 `wangjue`/`wangjue`），登录后界面会提醒修改密码（登录响应带 `default_password` 标记）。
- **部署到公网前必须先修改全部演示账号密码**；否则任何人都能登录操作这些居民。

## 真实外部模型（可选）

- 玩家自接模型：在“我的分身 → AI 规划”填写 OpenAI 兼容的 HTTPS 基础地址、API Key 与模型名；密钥经 Fernet 加密后存库，只在玩家在线时调用，每人每日有调用上限。
- “小镇模型”（系统居民深思与日报润色）通过 `.env` 的 `TOWN_TOWN_MODEL_BASE_URL / _KEY / _NAME` 配置；不配置时居民按规则生活、日报用模板，功能不缺失。
- 密钥只放 `.env`（已被 .gitignore 忽略），不进仓库、不进前端。

## Windows 本地开发

- 需要 Node.js 22+ 与 Python 3.12+。`npm run setup` 会创建 `.venv`、安装依赖并建库；`npm start` 打开 http://127.0.0.1:5173。
- `backend/requirements.lock` 中 `uvloop`、`zstandard` 已加 `sys_platform != "win32"` 标记（仅 Linux/macOS 安装，Windows 自动跳过，代码不依赖它们）；`PyYAML` 按 Python 版本分档（3.14+ 用 6.0.5，其余用 6.0.3），Windows 上无须安装 C 编译器。
- 若 `python3` 命令不可用（旧版 Windows 或未装 Python 启动器），可改用完整路径的 Python 运行 `scripts/setup.py` 与 `scripts/dev.py`。

## 数据库与升级

- v3 使用独立的 `.local/town-v3.db`，不会改写 v2 的 `.local/town.db`；指向带 v2 迁移记录的数据库时启动会拒绝改写并给出说明。
- 迁移用 Alembic：`alembic upgrade head && alembic check`；改动模型后必须补迁移并运行 `scripts/verify_sqlite_migration.py`。
- 停服期间不补算时间；重启后小镇从事件日志继续。
