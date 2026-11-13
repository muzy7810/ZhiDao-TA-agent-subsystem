# 智导 Z3 离线部署

目标系统：Ubuntu 24.04、Python 3.12、服务器无外网。部署不依赖 Docker、Node、Nginx 或 PostgreSQL；前端使用本机预先构建的 `dist/`，Python 依赖来自 `wheelhouse/`，业务数据使用隔离的 SQLite 副本。

## 布局

```text
z3/
  api/          FastAPI 源码
  dist/         已构建前端
  data/         SQLite 与归档
  wheelhouse/   Linux/CPython 3.12 离线依赖
  vendor/       固定 Git 运行时（可选）
  config.env    本机密钥和端口
  start.sh
  stop.sh
```

## 首次启动

```bash
cd ~/ai_education/z3
chmod +x start.sh stop.sh
cp config.env.example config.env
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
# 将输出填入 config.env 的 SECRET_KEY
./start.sh
```

应用只监听服务器 `127.0.0.1:18003`，模型直接访问同机 `http://127.0.0.1:9002/v1` 的 `Qwen3-8B`。不对外开放端口。

## 客户端访问

```bash
ssh -N -L 127.0.0.1:5189:127.0.0.1:18003 -p 60042 <SSH账号>@222.199.207.10
```

浏览器打开 `http://127.0.0.1:5189/login`。关闭 SSH 隧道后，服务仍在服务器运行，但客户端无法打开。

## 运维

- 状态：`curl -fsS http://127.0.0.1:18003/health`
- 日志：`tail -f logs/z3.log`
- 停止：`./stop.sh`
- 重启：`./stop.sh && ./start.sh`
- 数据库：`data/zhidao.db`；归档：`data/archives/`
- 演示登录：`DEMO_LOGIN_ENABLED=true` 且 `APP_ENV=test`；正式环境必须关闭。

更新代码时先备份整个 `data/`，保留 `config.env`，替换 `api/`、`dist/` 和需要更新的 wheelhouse 后重启。
