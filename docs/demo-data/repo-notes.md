# CampusMarket 仓库关键事实（供最终报告引用）

## 一、来源与版本

| 项 | 值 |
| --- | --- |
| 仓库 | https://github.com/AyQx1205/CampusMarket |
| 所有者 / 主分支 | `AyQx1205` / `main` |
| 本地解压路径 | `demo-data/CampusMarket-AyQx1205/AyQx1205-CampusMarket-811b692` |
| 代码版本（HEAD） | `811b692`（提交信息：修正前端跨域问题，2026-10-03T08:04:40Z） |
| 提交总数 | 2（`aea8d41 first commit` 2026-10-03T03:55:38Z → `811b692` 2026-10-03T08:04:40Z） |
| 仓库创建时间 | 2026-10-03T03:55:06Z |
| 最后推送时间 | 2026-10-03T08:04:58Z |
| 仓库体积 | 约 167 KB（GitHub API `size`） |
| Star / Fork | 2 / 0 |
| 主语言 | Python（GitHub 判定） |
| License | **无**（仓库根无 LICENSE 文件，GitHub `licenseInfo` 为 `null`） |
| 是否含 `.git` | 否（ZIP 解压物，非 clone，无法本地 `git log`） |

> **合规提示**：公开可见但未声明开源许可，默认保留所有权利。演示中作为"公开仓库源码"引用时应只做技术分析，不外部分发衍生代码。

## 二、语言构成（GitHub `languages` 字节数）

| 语言 | 字节 | 占比 |
| --- | --- | --- |
| Python | 134,970 | 约 54.0% |
| Vue | 76,987 | 约 30.8% |
| TypeScript | 34,651 | 约 13.9% |
| CSS | 2,298 | 约 0.9% |
| Mako | 650 | 约 0.3% |
| HTML | 306 | 约 0.1% |

## 三、文件与代码量（本地 UTF-8 精确统计）

统计方式：Python 以 UTF-8 读取全部文件，`行数 = "\n" 计数 (+末行无换行时 +1)`，含空行；全部文件均为 LF 结尾，无 CRLF。

| 指标 | 数值 |
| --- | --- |
| 文件总数（含全部） | **127** |
| 排除 2 个 `pnpm-lock.yaml` 与 `alembic.ini` 后的文件数 | 124 |
| 全部 127 个文件总行数 | **11,885 行** |
| 排除依赖锁与 alembic.ini 后 124 个文件总行数 | 8,947 行 |
| 源码文件数（`.py/.vue/.ts/.css/.mako/.html`） | 113 |
| 源码总行数（含空行） | **8,102 行** |
| 源码有效行数（非空行） | 6,825 行 |
| 源码字节数 | 258,109 字节 |
| Python | 65 文件 / 3,665 行 / 134,970 字节 |
| Vue | 20 文件 / 3,026 行 / 76,987 字节 |
| TypeScript（含 2 个 `.d.ts`） | 24 文件 / 1,260 行 / 42,898 字节 |
| CSS | 2 文件 / 113 行 / 2,298 字节 |
| Markdown（README + 2 个 PROMPT） | 3 文件 / 699 行 / 33,553 字节 |
| 最大源码文件 | `backend/PROMPT-backend.md`（16,064 字节 / 277 行） |
| 最大单文件（含非源码） | `frontend/pnpm-lock.yaml`（2,878 行 / 94,744 字节，依赖锁） |

## 四、目录结构

```text
AyQx1205-CampusMarket-811b692/
├── README.md                 # 141 行，唯一项目文档
├── package.json              # 根占位脚手架（test 脚本为 "exit 1"，与项目无关）
├── pnpm-lock.yaml            # 根占位锁文件（9 行）
├── .gitignore                # 24 行
├── backend/
│   ├── requirements.txt      # 40 行，全部 >= 下限，无 lock
│   ├── alembic.ini           # 51 行
│   ├── PROMPT-backend.md     # 277 行，生成后端代码用的开发提示词
│   ├── alembic/
│   │   ├── env.py            # 异步引擎版迁移环境
│   │   ├── script.py.mako
│   │   └── versions/20260922_0001_initial_schema.py   # 241 行，7 表+4 枚举+pg_trgm
│   ├── app/
│   │   ├── main.py           # 51 行，FastAPI 入口 + CORS + /health
│   │   ├── core/             # config / security / exceptions / logging / redis_client
│   │   ├── db/               # base（NAMED 约定 + Mixin）/ session（请求级事务）
│   │   ├── models/           # user / category / product / favorite / order / chat / enums
│   │   ├── schemas/          # pydantic v2：auth/user/product/order/favorite/common
│   │   ├── crud/             # user/category/product/favorite/order
│   │   ├── services/         # auth/user/product/favorite/order/cache
│   │   ├── api/              # deps.py + v1/{auth,users,products,favorites,orders,ai,router}
│   │   ├── ai/               # llm/prompts/memory/tools/agent/router + chains(4)
│   │   └── utils/            # 空包（仅 __init__.py）
│   └── tests/                # 仅 0 字节 __init__.py —— 无任何测试文件
└── frontend/
    ├── package.json / vite.config.ts / tsconfig.json
    ├── .env.development / .env.production
    ├── PROMPT.md             # 281 行，生成前端代码用的开发提示词
    ├── index.html
    ├── pnpm-lock.yaml / pnpm-workspace.yaml
    └── src/
        ├── api/              # request(150 行, 401 单飞刷新) + auth/user/product/order/favorite/ai
        ├── types/            # api/user/product/order/ai
        ├── stores/           # user（persist profile）/ ai（persist sessionId+messages）
        ├── router/           # index（10 路由）/ guards（登录守卫）
        ├── views/            # Home/Login/Register/ProductDetail/Publish/OrderList/Favorite/MyProducts/Profile/NotFound
        ├── components/       # layout(2) / product(3) / ai(3) / common(1)
        ├── composables/      # useAiChat
        ├── utils/            # format / storage
        └── assets/styles/    # main.css / variables.css
```

## 五、测试 / 容器 / 文档 / 规范 四项体检

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 测试文件 | **无** | `backend/tests/` 仅 0 字节 `__init__.py`；全仓库 0 个 `test_*.py`、0 个 `*.spec.ts` |
| 测试依赖 | 已声明未使用 | `requirements.txt` 末行有 `pytest>=8.3.0`、`pytest-asyncio>=0.24.0` |
| Docker | **无** | 无 `Dockerfile`/`docker-compose.yml`；且 `PROMPT-backend.md:21` 明文"禁止使用任何 Docker 相关内容"，属**有意不做** |
| docs 目录 | **无** | 无 `docs/`；API 文档仅依赖 FastAPI 自带 `/docs`（`main.py:30`） |
| CI | **无** | 无 `.github/`、无其他 CI 配置 |
| `.env.example` | **无** | `backend/.env.example` 缺失，但 `README.md:72` 指示 `cp .env.example .env` → 文档与产物不一致 |
| 工程脚手架 | 缺 | 无 `pyproject.toml`、无 `Makefile`；`frontend/` 无 `.eslintrc.cjs`、无 `.prettierrc`（但 `package.json` 有 `lint`/`format` 脚本，脚本因此跑不起来）、无 `public/`、无前端 README |
| 依赖锁定 | 仅前端 | 前端有 `pnpm-lock.yaml`；后端 `requirements.txt` 全为 `>=`，无 lock/约束文件 |
| LICENSE | **无** | 仓库根无 LICENSE，GitHub 判定 `null` |
| 代码规范工具 | 未配置 | 后端无 ruff/black/mypy 配置；前端有 lint/format 脚本但无配置文件 |

## 六、README 摘要（141 行）

- 定位：面向高校学生的二手交易平台，内置**服务型 AI 助手**（自然语言找货、AI 代写文案、智能定价、平台规则问答）+ 长辈模式。
- 技术栈表：Python 3.12 / FastAPI / SQLAlchemy 2.0 async / asyncpg / Pydantic v2 / Alembic；LangChain 1.0 `create_agent`（显式禁用 langgraph / AgentExecutor）；PostgreSQL 16（pg_trgm）+ Redis 7；JWT 双 Token（access 30min + refresh 7d，jti 白名单旋转）+ pwdlib Argon2id；Vue 3 + TS + Vite + Pinia + Element Plus + marked/DOMPurify。
- 运行环境：**WSL2 / Ubuntu 24.04**、Python 3.12、PG16、Redis 7、Node 20 + pnpm（README 全部为 bash 命令，无 Windows 脚本）。
- 快速启动：systemd 起 PG/Redis → 建库建用户并 `CREATE EXTENSION pg_trgm` → `pip install -r requirements.txt` → `cp .env.example .env` → `alembic upgrade head` → `uvicorn app.main:app --reload --port 8000` → `pnpm dev`（Vite 把 `/api` 代理到 8000，开发期同源无 CORS）。
- 核心功能自述：商品（发布/组合筛选/四排序/热门榜 Redis ZSet/浏览量/缓存旁路）、交易（下单金额快照 + 状态机 + 双视角列表）、收藏、用户（注册登录/资料/长辈模式）、AI 助手（11 个内部工具、Redis 记忆 TTL 24h、结构化输出、规则兜底、未配置 key 返回 5001）。
- 供应商切换：DeepSeek / 通义千问 / 智谱 / Ollama 四家 OpenAI 兼容 endpoint 的 `OPENAI_BASE_URL` + `LLM_MODEL` 对照表。
- FAQ 6 条：CORS、全 401（Redis fail-closed）、Redis 不可用的两类降级、Qwen thinking 与 `tool_choice` 冲突、`HasherNotAvailable`（pwdlib 需 argon2 extra）、Element Plus 按需引入的 `ElMessage` 样式。

## 七、重要发现：仓库内自带"开发提示词"文件

- `backend/PROMPT-backend.md`（277 行）：完整后端开发提示词，含目录结构、数据模型、接口清单、AI 设计要点、Redis 规范、工程规范。
- `frontend/PROMPT.md`（281 行）：完整前端开发提示词，含 API 契约、页面设计、AI 面板交互、request.ts 设计、路由与样式要求。

**价值**：这两份文件可视为 V1 需求的"原始出处"，能直接解释"为什么某些能力缺失"——提示词里列了但代码没实现，例如：
`POST /ai/chat/simple`、`POST /ai/listing/price`、`WS /ai/chat/ws`、`/ai/chat` 的 SSE 流式、接口限流（`rate:{user_id}:{path}` 滑动窗口）、`.env.example`、`tests/` 用例、`pyproject.toml`、`Makefile`、前端 `.eslintrc.cjs`/`.prettierrc`。
→ 这批"要求了但没做"的项，正好是《V1-V2差距与源码对照.md》中"部分/无"判定的证据来源，也让 V2 的提升方向有据可依。

## 八、代码质量观察（演示可用的"亮点"证据）

1. **并发正确性**：下单用 `SELECT ... FOR UPDATE` + `populate_existing` 防超卖（`crud/product_crud.py:22-38`）；收藏数用 `greatest(count+delta, 0)` 原子增减防负。
2. **异步坑治理**：`TimestampMixin.__mapper_args__ = {"eager_defaults": True}` 避免 UPDATE 后 `updated_at` 过期触发 `MissingGreenlet`（`db/base.py:41-50`），注释写明根因。
3. **事务边界**：请求级事务在 `db/session.py` 统一 commit/rollback，service/crud 不写 commit。
4. **缓存一致性**：详情缓存 TTL 300s + 主动失效 + 损坏回源（`services/product_service.py:30-55`）。
5. **认证安全**：登录失败提示统一防学号枚举；refresh 旋转 + 白名单；认证链路 fail-closed 与缓存降级策略显式区分（README FAQ 亦有说明）。
6. **AI 工程化**：统一 `with_structured_output`、无正则解析；before 校验器清洗 LLM 输出的 `"None"/"约50元"`；`LLM_DISABLE_THINKING` 兼容 Qwen。
7. **反向风险**：`core/redis_client.py:22` 的 `RATE_LIMIT` key 与 `core/exceptions.py:85` 的 `RateLimitError` 是**预留未实现**（全仓库无限流逻辑）——演示中"看起来有其实没有"的典型例子。

## 九、源码 ZIP（后台上传件）

| 项 | 值 |
| --- | --- |
| 路径 | `demo-data/CampusMarket-source.zip` |
| 内容 | 仓库根目录全部内容平铺在 ZIP 根：`backend/`、`frontend/`、`README.md`、`.gitignore`、`package.json`、`pnpm-lock.yaml` |
| 条目数 | **127**（全部为文件条目，无目录条目） |
| 压缩包大小 | **180,874 字节**（176.6 KB / **0.17 MB**） |
| 展开后大小 | 391,295 字节（382.1 KB / 0.37 MB） |
| 压缩率 | 约 46%（压缩后 163,770 字节） |
| 路径分隔符 | 统一 `/`（Python `zipfile` 写入，跨平台解压不会拍平目录） |
| 排除内容 | `__pycache__`、`.git`、`*.pyc/*.pyo`、`node_modules`、`.venv`、`dist`、`.env`（源目录本身也不含这些） |
| 安全性 | 无绝对路径、无 `..` 穿越、无反斜杠条目 |
| 平台限制对照 | 大小 50MB 上限 → 用 0.17MB（0.3%）；展开 200MB 上限 → 用 0.37MB（0.2%）；条目 5000 上限 → 用 127（2.5%） |
| 校验 | `zipfile` 回读 127 条目，文件名与源目录逐一对应 |

**打包命令（可复现）**：Python `zipfile.ZipFile(..., ZIP_DEFLATED, compresslevel=9)` + `os.walk` 跳过 `__pycache__/.git`，`arcname` 转 `/`。未使用 PowerShell `Compress-Archive`，因为其条目分隔符在部分实现下为 `\`，Python 解压时会把目录拍平。

## 十、结论

- 这是一个**功能完整度较高、工程化完备度较低**的单人 5 小时提交（2026-10-03 03:55 → 08:04）：主交易闭环 + AI 助手 + 前后端全链路可演示，但测试、CI、容器化、文档、性能、角色权限基本为空白。
- 因此：对照 **V1（源码反推）** 进度约 **95%**；对照 **V2（高阶目标）** 进度约 **25%~35%**。这一"同仓库、两套基线、两个进度"的对照，正是本项目演示"代码感知 + 进度可信 + 差距可解释"的最佳素材。
