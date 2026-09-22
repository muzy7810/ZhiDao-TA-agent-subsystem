# 智导 · 多智能体智能助教子系统（V0.1）

"1+8" 多智能体虚拟研发团队：1 个调度者 + 8 个角色智能体，为课题组提供全天候分岗位答疑。
V0.1 为对话骨架收缩版：部署起来、以种子演示组为单位、9 个角色能对话且路由正确。

## 技术栈

- 后端：FastAPI + SQLAlchemy + Alembic + PostgreSQL，LLM 走 DeepSeek（OpenAI 兼容，SSE 流式）
- 前端：Vue 3 + Element Plus + markdown-it + highlight.js
- 调度路由：L1 关键词词典 → L3 LLM 分类 → 多轮保持 → 兜底（L2 语义层 W3 再上）
- 部署：Docker Compose（web / api / db）

## 快速启动

```bash
# 1. 配置环境变量（Key 不落库、不进 Git）
cp .env.example .env   # Windows: copy .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 2. 一键启动（api 容器会自动执行 alembic 迁移 + 种子数据）
docker compose up -d --build

# 3. 访问
#    前端：http://localhost:8080
#    API 文档：http://localhost:8000/docs
```

本地开发（不跑 Docker）：

```bash
# 后端（需本地 PostgreSQL，.env 里 DATABASE_URL 指向它）
cd api && pip install -r requirements.txt
alembic upgrade head
python -m app.seeds.seed
uvicorn app.main:app --reload --port 8000

# 前端
cd web && npm install && npm run dev   # http://localhost:5173，已代理 /api 到 8000
```

## 种子账号

| 账号 | 密码 | 角色 | 说明 |
|---|---|---|---|
| admin | Admin@123456 | 管理员 | 首次登录强制改密 |
| teacher001 | Teacher@123 | 教师 | V0.1 仅可查看组列表 |
| ta001 | Ta@123456 | 助教 | 指导 G01 / G02 |
| stu101 | Stu@1234 | 学生 | 第1组组长 |
| stu102 / stu103 | Stu@1234 | 学生 | 第1组组员（与 stu101 同组，验证共享会话） |
| stu201~stu203 | Stu@1234 | 学生 | 第2组 |

## V0.1 冒烟清单（验收脚本）

1. [ ] 管理员 admin 初始化登录 → 弹出强制改密框 → 改密成功进入系统
2. [ ] stu101 登录 → 看到本组（第1组·智能校园问答助手）与 9 角色头像入口
3. [ ] 提问「docker compose 怎么部署」→ 界面显示「由 部署工程师 回答」→ 回答 Markdown 渲染、代码高亮
4. [ ] 点击「产品经理」头像 → 输入定向问题 → 标注「定向咨询」且回答风格符合人设
5. [ ] stu102 登录（同组）→ 会话列表能看到 stu101 的会话 → 打开并追问（如「继续」）→ 上下文保持，路由延续上一角色
6. [ ] 会话列表点「归档」→ 状态变为已归档；「恢复」可还原

## 目录结构

```
api/    FastAPI 后端（app/ 业务源码，alembic/ 迁移，13 张表一次建齐）
web/    Vue3 前端（登录页 + 会话页）
docs/   协作规范与模块任务书
docker-compose.yml / docker-compose.prod.yml
.env.example
```

## 协作开发（两人分工）

- **主负责（Maintainer）**：整体开发线（智能体/会话/认证、建组与规划），审核 PR、合并 main、部署
- **辅助（Contributor）**：代码感知线（Git 接入、进度快照、进度页），经 feature 分支 + PR 交付

文档导航（改代码前必读对应篇）：

| 文档 | 内容 |
|---|---|
| [docs/01-协作开发规范.md](docs/01-协作开发规范.md) | 分支模型、commit/PR 规则、审核清单、版本回溯 |
| [docs/02-API对接规范.md](docs/02-API对接规范.md) | 接口契约、错误格式、SSE 事件、新增接口步骤 |
| [docs/03-数据库规约.md](docs/03-数据库规约.md) | 迁移流程、红线、表属主地图 |
| [docs/04-环境说明.md](docs/04-环境说明.md) | dev / staging / prod 三环境跑法 |
| [docs/05-代码感知模块任务书.md](docs/05-代码感知模块任务书.md) | 辅助同学的模块任务书（可直接交给其 Agent） |

CI（.github/workflows/ci.yml）：每个 PR 自动跑后端 lint + 冒烟 + 前端构建，绿了才允许合并。

## 版本边界（V0.1 不含）

Excel 建组、任务书录入与版本、研究规划生成、Git 进度感知、FAQ 沉淀、人设编辑、会诊模式 → V0.2 / V0.3。
