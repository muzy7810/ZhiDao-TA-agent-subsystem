# 智导 Agent 交接指南

最近更新：2026-12-02（北京时间，腾讯云部署准备）。这是智导项目唯一的日常交接文件。

当前远端 main 为 `ea39ec3`（#63 已整合，main CI 成功）。本轮用户要求部署到腾讯云、使用类似 EclipSay 的自定义域名；目标先按 `zhidao.zaneclipse.com`。独立分支 `feature/tencent-cloud-deploy` 正在准备，**尚未部署或改 DNS**。腾讯云控制台与本机 CloudBase CLI 登录均过期，已在 Edge 打开官方扫码登录页，等待用户登录后核对已有资源与费用。EclipSay 的环境与域名不在修改范围。历史章节中的 Draft/NO-GO 是对应日期的记录，不能当作本轮部署授权或当前 PR 状态。

## 0. 每轮怎么接手

> 接手智导项目。以私有仓库 muzy7810/ZhiDao-TA-agent-subsystem 的远端 main 为准。先检查本机未提交改动，获取最新 main，完整阅读根目录 AGENT_HANDOFF.md；日常交接只读这一份，不依赖聊天历史、记忆、README 副本或旧交接包。按本轮目标检查相关源码、数据或服务。每轮结束前更新 AGENT_HANDOFF.md，写下实际变更、验证、未验证项和下一步；没有改代码也要更新。保护已有数据和账号，按分支、PR、CI、squash 流程交付。

- 远端 main 是基准；先检查 `git status --short --branch`、当前分支及已有修改，再 `git fetch origin main`。干净且只落后时用 `git merge --ff-only origin/main`；有未提交改动或分叉时保留现状，从 `origin/main` 另建分支或工作树，不重置、不覆盖。另有进行中分支时先核对交接末尾及对应 PR。
- 本文件应独立说清当前状态、功能与权限、操作路径、约束和下一步。只有任务确实涉及实现细节、原始验收或历史证据，才打开相应源码/专项文档；专项文档和旧本机副本不再是开工必读。
- 每轮结束前更新相关正文和末尾「最近一轮」，至少记录日期、基线/分支、做了什么、验证范围、未验证项和下一步；有 PR 时记录链接或编号，合并后核对远端。长期有效信息留在对应章节，过期运行状态改为有日期的历史证据，不堆聊天流水账。仅有交接变化时用纯文档差异，勿夹带无关修改。
- 用户最新明确指令优先。没有新增功能需求时，接手、核验、更新交接即可；不擅自改业务、买服务、联系同学、重跑数据导入或恢复运行环境。正常做已授权的工作，缺真实前置条件再说明。
- 密钥、密码、私钥、认证头、生产连接串、带访问权限的 URL、真实任务书/学生源码包、原始模型输出、数据库和归档不入库、不外发。交接只记安全的位置、读取方式和必要摘要。

## 1. 仓库、基线和当前状态

合并前的主线为 `f267ee6`（#64）。该次接手核验确认分卷附件未改变源码，保留了原工作树、开发库与环境配置；当时 8000、5173、9002 均未监听。这是合并前的历史记录，当前运行状态需重新检查。

| 项目 | 接手时已核对的情况 |
|---|---|
| 私有仓库 | [muzy7810/ZhiDao-TA-agent-subsystem](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem)，通过本机已授权账号访问 |
| main 最后已合并功能基线 | `10779a4`（PR #54，Git 扫描部署文件和源码后缀按小写判断） |
| 本轮取到的远端 main | `cc5126814929e3d3cf101a58ac18d43bf5cbe460`。`10779a4` 之后有 #55、#56 文档和 `3f8533c`、`cc51268` 两次分卷 ZIP 上传；逐文件核对，未改跟踪的应用、部署或 CI 文件。分卷是交付附件，不是工作树源码，也不作为执行入口 |
| 进行中的试运行审计 | [Draft PR #58](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/58)，独立分支 fix/pilot-audit-round-one，实现提交 84608bd，基于 cc51268；#57 开始时仍开放，#58 已包含其交接与 README。两个 PR 的交接需在合并前对齐，以 GitHub 实际状态为准 |
| 进行中的第二轮体验优化 | [Draft PR #59](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/59)，feature/ux-task-closure，以 #58 的 b443d3b 为 base；第三轮取到的 #59 头为 eb92807。接手时 #57/#58/#59 均开放，三者 CI 绿；待审查后重新核对主线和堆叠差异。 |
| 第三轮验收与修复 | [Draft PR #60](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/60)，`fix/independent-pilot-verification` 叠在 #59 的 `eb92807`，包含 #58 的 `b443d3b`。核心实现 `b59e040`、`3ef1f81`；合并或改 base 前核对最新远端。 |
| 当前发布候选 | `release/zhidao-rc`，以 #62 `91a110a` 为基线并包含 #58–#62，base 为 main `cc51268`。隔离、有人引导演示 GO；真实课程及生产 NO-GO。启动、证据和门槛见 [最终发布候选](docs/29-发布候选.md)。 |
| 本机服务（2026-11-11） | 后端 `8000/health`、前端 `5173/`、Qwen 隧道 `9002/v1/models` 都未返回 HTTP；Docker Linux 引擎未连接。上一轮只探测，未启动；审计仅使用隔离浏览器服务和临时模型隧道。旧公网入口不可用作现地址 |
| 隔离 RC 服务（2026-11-13） | 前端 `127.0.0.1:18251`、隔离后端 `127.0.0.1:18250`、Qwen 隧道 `127.0.0.1:9002` 均在监听；生产构建、五角色入口和真实 Qwen SSE 已实测 |
| 服务器 Z3（2026-11-13） | `g02:/home/zhangjiacheng/ai_education/z3` 使用离线 venv 单进程部署，监听 `127.0.0.1:18003`；本机 SSH 隧道 `127.0.0.1:5189 → 18003`，真实 Qwen SSE 已通过 |
| 本机开发库（2026-11-11） | 在第 6 节的真实代码仓库 `api/dev_data/dev.db`，只读查得迁移 `0009`、G01/G02/G03，快照分别为 #1、#2–#3、#4–#7，G02/G03 各 1 条风险，归档目录存在。备用 clone 没有该开发库 |
| 交付边界 | 四端核心功能及 Ant 工作台已有可操作实现；做过本地生产演练及临时公网演示。未有全天候正式托管。用户有腾讯云域名 `zaneclipse.com`，曾计划子域名 `zhidao.zaneclipse.com`，选择暂不付费 |

历史上 #39/#40 完成账号、审批、批量、任务书与源码 ZIP 集成；#42–#44 完成风险、快照调度、提醒；#45 做认证、导入、证据及并发加固；#46 统一 Ant 工作台；#47 完成生产初始化、限流和 SSE 收尾；#48 是旧交接。#49 加队友本地试用包，#50 关闭 Qwen3 思考段，#51 恢复 Git 进度感知，#52 更新交接，#53 兼容模型的 `next_steps` 对象数组，#54 修正 Git 扫描大小写，#55 补 G02，#56 调整开工口径。旧 Issues #10/#16/#19 于 2026-10-27 核对为关闭，不据旧指派推断同学还欠交付。“85%”“161 项冒烟”等旧口径失效。

## 2. 产品、角色与业务主线

高校 AI 课程项目指导平台：串联任务书、研究规划、进度证据、风险、提醒和组内问答。Vue 3 / Element Plus / Vite；FastAPI / SQLAlchemy / Alembic；开发 SQLite、生产 PostgreSQL 16；模型支持 DeepSeek 兼容 API 或 vLLM，APScheduler 单进程调度；Python 3.11 / Node 22 是 CI 口径。UI 延续现有 Ant 工作台；无反馈不重复重构。API/package 的版本号 0.1.0 不代表完成度。

| 身份 | 主要入口与边界 |
|---|---|
| 管理员 | `/admin/users`、`/admin/users/import`、`/admin/logs`、`/admin/stats`：账号生命周期、审计、调度与用量。没有教学过程资料、风险处置、FAQ 或人设管理权限 |
| 教师 | `/admin/dashboard`、`/admin/manage`、`/admin/faq-stats`：全班看板、编组、分配助教、教学只读详情、风险、组提醒。不能管理平台账号，不能替学生生成规划或上传源码 |
| 助教 | `/admin/my-teams`、`/admin/faq-admin`、`/admin/personas`：所带组进度、FAQ 审核、人设版本和试问、风险、组提醒。不能查看其他助教组详情、编组或建号 |
| 学生组长 | （#59 默认项目首页 /home）`/chat`、`/team`、`/plan`、`/progress`、`/faq`、`/notifications`：本组任务书、工期、规划、审批、源码与快照、组内会话和个人提醒 |
| 学生组员 | 同学生入口。首页任务提示为组内任务，不是给本人分配。增删任务走组长审批（批量接口同样受限）；可在权限范围内维护状态、上传源码、刷新进度或查看本组资料 |

教师/助教共用 `/admin/teams/:teamId`、`/admin/risks` 和 `/admin/notifications`。权限在服务端判断，跨组资源返回 404；隐藏按钮只是界面辅助。会话按组共享。教学流程：

1. 管理员首登改密、建或导入账号 → 教师导入分组并分配助教。生产不能用学号自动生成学生密码；开发演示才保留自动建号。
2. 组长在「项目与任务书」上传 PDF/DOCX/MD/TXT 并设置开始日期/总天数；只提取文本，保留版本。任务书 `mode=taskbook` 提取显式周计划；`auto` 优先 AI，失败或周次不一致时回退原文提取。长任务书可能触发回退或返回错误，不能记成 AI 生成成功。
3. 学生在「本组进度」选 ZIP 或 Git，生成带规则/模型估计的快照；#58 对明确错配的源码显示待核对，不给分。教师、助教查看同一证据、处理风险、发组提醒；学生从个人通知页查看并标已读。
4. 定时器默认北京时间 02:00，只重新评估已有 ZIP 的组，之后扫描风险；不会自动拉 Git 或读取学生本机代码。本地演示通常关闭调度。手动与定时共用评估逻辑，定时按 `(team_id, scheduled_day)` 去重，单组失败隔离，手动不受该键限制。
5. 通知发出时固定收件人，转组仍可回看已收消息；新成员不补收旧消息；`request_key` 让重试不重复发。

问答包含八种专业角色和编排（`pm`、`project_manager`、`frontend`、`backend`、`algorithm`、`test`、`ui`、`deploy`）及 `dispatcher`。支持自动路由、定向、短追问和多角色会诊；#58 默认单角色，手选 2–4 个角色才会诊。FAQ 用字符 bigram Jaccard 匹配，命中直接返回；未做向量 FAQ/embedding 路由。系统不替学生改代码、执行训练、安装依赖或运行上传代码。

## 3. 进度证据与接口

- ZIP：`POST /api/v1/progress/{id}/archives`，默认 50MB、单文件 10MB，限制条目数、路径、展开大小和压缩比。只静态解析；同最新 SHA256 复用归档版本和上传时间。新评估先复核归档哈希，缺失或损坏提示重传。ZIP 没有 Git 证据，`commits_7d` 为未知，不能把上传次数当提交。
- Git：`POST /api/v1/progress/{id}/repo` 设置/清空 `repo_url`，同组共享；`POST /api/v1/progress/{id}/refresh` 的 `{"source":"git"}` 浅克隆（深度 200）并取近 7 天提交数、numstat 净增量和静态结构。远端 main 基线曾接受 HTTP 与本地文件地址；#58 在绑定与刷新两处仅接受公开 GitHub HTTPS（禁止重定向、子模块、符号链接和用户提供的端口/查询），并限制克隆时长、大小与并行数。私库不支持；真实本地 Git 仓库只在测试内替换网络传输，不开放运行时 file 协议。`ZHIDAO_GIT_PROXY` 仅用于 Git 子进程。默认刷新为 ZIP，亦可显式传 `{"source":"zip"}`。
- 两轨使用同一套结构标记与融合评估；Git 快照标 `metrics.source=git`、`algorithm_version=git-evidence-v1`，含来源与真实近期提交，但未验证提交者身份。ZIP/Git 不证明源码可运行、测试通过或完成部署；进度是估计，旧快照不是实时数据。
- 快照保留当时任务书/规划版本及源码依据，后续编辑不改写历史；前端提示过时及旧规划依据。模型调用失败、输出校验失败各有 warning；没有真实模型时说明规则回退。#53 已兼容 Qwen 常见的 `[{step,acceptance}]`，#54 修复 `Dockerfile`、`Main.PY` 等大小写差异。
- API 根路径 `/api/v1`，JSON、JWT Bearer、整数 ID、ISO 8601；上传 multipart、对话 SSE。错误 `detail` 用用户能理解的中文，不泄露底层内容。SSE 用已有 `sse_event()` 和 `streamChat()`：`meta` → `delta`（会诊在各段前插 `segment`）→ `done` 或 `error`；#58 在整轮提交后才发 done，明确错误不写历史；意外断流只收尾一次。#59 在页面内用同一 UUID 恢复已保存的聊天；换页或刷新后看历史，未持久化草稿。

## 4. 源码地图和协作门禁

| 工作 | 从哪里查 |
|---|---|
| 启动、配置、登录与权限 | `api/app/main.py`、`config.py`、`api/{auth,deps,accounts,teams}.py`、`core/{security,rate_limit}.py`（均在 `api/app/`）；前端 `web/src/{router,stores,roleAccess.js}` |
| 任务书、规划、审批 | `api/app/api/{plans,task_requests}.py`、`services/{taskbook_files,taskbook_structure,plan_generator}.py`；前端 `TeamView.vue`、`PlanView.vue` 及 `ProjectSetup/TaskBulk/TaskRequests` 组件 |
| ZIP、Git、评估 | `api/app/api/progress.py`、`api/app/services/progress/{source,analyzer,code_signals,evaluation,job}.py`；前端 `Progress.vue`、`SnapshotView.vue` |
| 教学看板、风险、提醒、调度 | `api/app/api/{dashboard,risks,notifications}.py`、`api/app/services/{risk_engine,scheduler}.py`；前端 `Dashboard/TeachingDetail/RiskList/NotifyCenter.vue` |
| 对话、角色、FAQ | `api/app/api/{agents,sessions,personas,faq}.py`、`api/app/services/{agent_runtime,dispatch,router,llm_gateway,faq_matcher}.py`；前端 `web/src/api/chat.js`、`Chat.vue` |
| 数据与部署 | `api/app/models/`、`api/alembic/versions/`（#58 head 0009；#59 新增 0010 聊天回执）、`docker-compose*.yml`、`web/nginx.conf`、`.github/workflows/ci.yml` |

从最新 main 建 `feature/*`、`fix/*` 或 `docs/*`，小步 Conventional Commits（中文描述）。检查范围、凭据、接口/迁移及相关测试；接口/表变化与同一 PR 的 docs/02、docs/03 同步。迁移只新增，不改已发布迁移，禁止直接改正式库。推分支、按模板提 PR、主负责 review、CI 全绿才 squash，合并后核对远端、删除已合并分支；不直推 main、不 force push，回滚走 revert。发布用已验收的指定提交或标签。日常任务只读本交接；下面是按需取证的入口，不要求顺读。

- 接口/数据库细节：[docs/02](docs/02-API对接规范.md)、[docs/03](docs/03-数据库规约.md)。看对应功能及后续增补；旧接口/表清单并非当前完整契约。
- 部署和证据：[docs/09](docs/09-部署手册.md)、[docs/16](docs/16-进度交付集成记录.md)、[docs/18](docs/18-功能补齐与任务书验收.md)、[docs/19](docs/19-对抗审查与真实源码验收.md)、[docs/20](docs/20-前端统一优化与验收.md)、[docs/21](docs/21-上线前审查.md)、[docs/22](docs/22-演示数据与G02接管说明.md)。旧 docs/12、docs/13 或统一部署说明仅供回溯。

## 5. 本地演示、模型与生产边界

- **默认本机原生演示**：有演示任务再启动。第 6 节启动器目录双击 `启动本地演示.cmd`（调用 `start-local.ps1`）：SSH 隧道 9002 → 后端 8000（真实 checkout 的 `api/` 运行 Uvicorn `app.main:app`）→ 前端 5173（该 checkout 的 `web/` 运行 Vite）→ 打开登录。关闭服务窗口会停服；若开发重启后 JWT 失效，重新登录即可。先核对目标库和端口归属，勿覆盖其他服务、清库或重置口令。
- **健康探测**：直接请求 `http://127.0.0.1:8000/health`、`http://127.0.0.1:5173/`、`http://127.0.0.1:9002/v1/models`，绕开系统代理（`curl.exe --noproxy '*'` 或 `httpx.Client(trust_env=False)`）。三者通也只证明可访问，实际演示再实测登录、SSE 流式及所需角色路径。
- **学院模型**：本机启动脚本保留已授权 SSH 目标、端口和转发参数，用现有免密配置，勿打印、替换或转交。服务为 Qwen3-8B/vLLM，`DEEPSEEK_BASE_URL=http://127.0.0.1:9002/v1`、`DEEPSEEK_MODEL=Qwen3-8B`、`LLM_LOCAL=true`，其余从本机配置读取。网关在本地模式禁用思考段（`chat_template_kwargs.enable_thinking=false`），DeepSeek 云端路径不受影响。旧 DeepSeek 配置备份在本机 `api/.env.deepseek.bak`；只有需要且获授权才恢复并重启。2026-11-12 已用独立临时通道重测 10 个合成聊天及 3 份合成 ZIP；未启动演示 9002，未使用真实学生数据。错误前提样本改善，会诊重复和长问题控制未通过教学验收。
- **开发数据与脚本**：启动时后端工作目录为 `api/`；`DATABASE_URL=sqlite:///./dev_data/dev.db`、`SOURCE_ARCHIVE_DIR=dev_data/archives`、`SCHEDULER_ENABLED=false`。备用的 `run_backend_demo.ps1`、`run_frontend_demo.ps1` 和日志见第 6 节，两脚本也指向真实 checkout。需要 Git 时给该进程加 PATH，并按需用本机代理。
- **临时公网演示**：仅用户需要时再恢复；先查 `docker version`、`docker ps`，识别独立 compose 项目和卷，再取新入口并实测外网 HTTPS、登录、SSE。2026-10-30 曾见 `zhidao-temporary-demo` 三容器运行（回环 API 18001、Web 18081、DB 15436），旧 `zhidao` 已退出；本轮 Docker 引擎不通，容器和卷状态未重新确认。不要把旧隧道 URL 当当前入口，不发布原生开发模式或默认账号，不未经确认启停该 Docker 环境。
- **正式部署**：单机单 API worker，PostgreSQL 16，Docker Compose v2；使用两份 compose 文件及单独 `.env.prod`（从模板建），生产 overlay 强制生产模式。稳定随机 SECRET_KEY（至少 32 字节）、独立 PostgreSQL 密码、真实模型配置、明确 HTTPS CORS 来源、空库初始管理员首登改密。生产拒绝示例或可猜测账号密码，不覆盖已有管理员。内部 API、DB、Web 只绑回环，宿主 HTTPS 反代保留 SSE（读取最长 300 秒）及上传限制（至少 51MB）。生产登录按账号 10 次/分钟、来源 100 次/分钟，429 处理 `Retry-After`；网关来源可能聚合，不能简单增加 worker。正式规模还需可信代理、共享限流、外置或协调调度、压测、监控和恢复演练。PostgreSQL 用逻辑备份并成套保留归档卷，先在隔离环境演练恢复；勿直接覆盖正式库。历史演练不代表正式上线。

## 6. 原电脑路径与操作经验

| 内容 | 路径/说明 |
|---|---|
| 真实代码仓库和演示库 | `C:/Users/老猫/.codex/.chatgpt-projects/g-p-6ad21359bb4c8191a5eb9f85202b8c15/ZhiDao-TA-agent-subsystem`；库/归档在 `api/dev_data/` |
| 本地资料目录（非仓库） | `C:/Users/老猫/Documents/ChatGPT/智导`；其中 README、旧提示词和交接清单均是旧快照，不作新交接入口。G03 材料见下 |
| 备用 clone 和 G02 材料 | `C:/Users/老猫/Documents/deepseek-harness/default-workspace/` 下的 `ZhiDao-TA-agent-subsystem/`（本轮查无演示库）、`demo-data/`（G02 材料）、`_demo_backup/`（辅助脚本、备份和日志） |
| G03 本地材料 | `C:/Users/老猫/Documents/ChatGPT/智导/演示补充-G03-20261030/`；含 V1/V2、源码 ZIP、说明、`evidence/`、`backup-20261030-163142/`；账号文件只在本机读取 |
| 原生启动器 | `C:/Users/老猫/Documents/Codex/2026-10-23/skill-awsome-design-github/outputs/临时演示/`；历史 Docker 脚本在同任务根 `work/temporary-demo/` |
| 工具 | 真实仓库 `.venv/Scripts/python.exe`；Node 22 在 `C:/Users/老猫/.cache/node22`；捆绑 Git 在 `C:/Users/老猫/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd`；备用 gh 在 `C:/Users/老猫/gh-cli/bin/gh.exe` |

- 优先使用当前 PATH 的 git/gh。2026-11-11 普通 `git fetch origin main` 成功；此前 GitHub/pip 出网曾需本机代理 `127.0.0.1:7890`。遇到证书中文路径问题，可按需对单次 Git 命令用 `-c http.sslBackend=schannel` 和当前可用代理，不修改全局配置。
- Windows PowerShell 5.1 含中文脚本用 UTF-8 BOM，.cmd 内容尽量纯 ASCII。后台进程若随执行会话退出，已有启动器优先；历史 WMI 脱离会话启动不继承环境变量，需要在脚本里显式设工作目录、PATH 和 DB/归档配置。通过工具创建后台进程用隐藏窗口，只有用户需要交互才打开可见窗口。
- 本机脚本访问回环要绕代理。SSH 不通先排隧道和端口，不重装公钥、不替换配置。登录脚本注意限流，页面过期先重新登录。Docker Desktop 曾自动更新后退出；先查状态，不把引擎未启动误判为业务故障。
- 队友试用：已接受私库邀请的协作者用 Python 3.11+、Node 22，运行 `teammate/配置环境.cmd` 和 `teammate/启动.cmd`；使用自己的模型配置。反馈走负责人和 PR。

## 7. 演示数据与讲法

| 组 | 2026-10-30 建立的证据和用途 |
|---|---|
| G01 | 原「智能校园问答助手」开发数据；保留原账号、快照和归档。不要当作清理目标 |
| G02 | [CampusMarket](https://github.com/AyQx1205/CampusMarket) `811b692`（127 文件，108 源码文件，8,072 行），V1 源码反推、V2 更高目标；ZIP/Git 双轨、Qwen 融合 37.5%、规则风险 `test_missing`（中风险 open）。工期 2026-10-03 起 45 天，当时应达 62.2%、yellow；当前值看页面。规划是任务书原文回退，测试目录空占位，原仓库无 LICENSE。当时核对 ZIP 与上游文件一致、归档哈希、结构重算及独立复核 144 项通过。学生账号 `stu201`，详细材料在本机和 [docs/demo-data](docs/demo-data/) |
| G03 | [Flask-TODO-APP](https://github.com/Swappy514/Flask-TODO-APP) `6fc249185b3d299eb2239b0050f232184827e704`（MIT，保留许可；25 跟踪文件，13 个非空源码文件，621 行）。通过真实 API 导入，未执行第三方代码。V1 是源码基线，V2 是更高目标；同一份 ZIP，#4 V1/ZIP 50%，#5 V2/ZIP 42.5%，#6 是额外重复 ZIP，#7 才是 V2/Git 42.5%。规则层始终 50%，V2 Qwen 层 35%；无生成规划，避免自报任务干扰。#4/#5/#7 均真实 Qwen，无回退；教师扫描得 1 条 `test_missing`，重复扫描无新增。独立核验 26/26；写入前的数据库和归档备份保留，G01/G02 与原 9 个账号不变 |

学生侧优先用 G03 的 `demo301`（口令见第 6 节 G03 本地账号文件）登录 → 「项目与任务书」看 V1/V2 → 「本组进度」看 #7 的 Git 来源、621 行、模型建议 → 历史比较 #4/#5。2026-10-30 浏览器已实看 G03 进度、V2、Git 绑定、42.5% 与 #4–#7；未逐页重新验收，不假定浏览器现在仍登录。G02 学生及 `teacher001`、`ta001`、`admin` 使用本机已有演示配置；不要为演示重置口令。教师可从「教学风险」筛 G02/G03 并查看全班看板；学生只展示进度里的测试建议。

现场可展示已存快照，不必重新导入、刷新或付费。若明确要现场 Git 刷新，先确认 Git、代理、9002 与模型；新快照分数可能变化。公开仓库作者的提交不计作演示组贡献；近 7 天无上游提交不表示本组停工。相同静态结构在不同目标下估计不同，不是测试通过率或精确的功能完成比例。V2 目标及模型建议不冒充系统已检测的风险。

## 8. 验证与下一步

- 日常代码变更按范围测试：`ruff check api/app api/scripts`，仓库根用 `.venv/Scripts/python.exe -X utf8 api/scripts/verify_endpoints.py --report <临时目录>/zhidao-api-contract.json`、`api/scripts/smoke_release.py`；前端在 `web/` 使用 Node 22 执行 `npm ci`、`npm test`、`npm run build`；检查 `git diff --check`。`verify_endpoints.py` 已运行八套隔离用例，避免重复整套。PG 迁移和并发另走 CI；并发脚本只接空的 `*_adversarial` 隔离库，禁止用真实业务库。
- 历史证据：2026-10-30 进度 62/62（Git 双轨、大小写、模型对象数组回归）、活跃接口 60/60、生产回归 45 项，功能基线 #53/#54 CI 绿。较早生产演练记录有 547 项、PG 迁移 40/并发 18、前端测试 7，以及真实模型、浏览器、备份恢复记录。历史通过、接口覆盖、真实模型质量、浏览器验收、公网可用性分别陈述，不互相替代。真实源码复测用 `api/scripts/audit_student_projects.py`；`--live-model` 会发送静态证据并调用配置的模型，未参与不能标为成功。
- 开发回归另有 web/ 下的 npm run test:e2e，使用临时 SQLite、合成班级、真实浏览器与模拟模型。使用 Edge 时设 ZHIDAO_BROWSER_CHANNEL=msedge；可用 ZHIDAO_BROWSER_PYTHON 指定虚拟环境 Python。真实模型仅在已有授权的环回通道上使用 api/scripts/audit_pilot_model.py --port <端口> --report <临时文件>，脚本只用合成数据。
- 功能范围冻结。只处理放行阻断：受控课需教师独立评分、真人/真机、授权与课堂网络；正式部署需目标 HTTPS/SSE、成套恢复、容量、监控和指定版本回滚。当前任务 Web 并发已保护；多进程同键模型调用可能重复，数据库仍去重。
- 发布说明如实写实际修改、验证、PR、限制，不把分数或测试数量换算为项目百分比，不把历史演练写成现网运行。

## 9. 上一轮 · 2026-11-12 第一轮审计与自主修复

- 基准：从远端 main 的 cc51268 建立独立分支 fix/pilot-audit-round-one，实现提交 84608bd、[Draft PR #58](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/58)。接手时 [PR #57](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/57) 未合并，完整读取并移植其交接。未合并或推送 main，未部署，未动演示库、归档、配置或账号。详细问题台账、五角色预期/实际/恢复及 A–G 结论见 [第一轮试运行审计](docs/23-第一轮试运行审计.md)；开工仍只需读本文件。
- 对话与 FAQ：先读历史后构建模型输入，当前问题只出现一次；流中为预览；完成后一次保存整轮才发送 done，失败仅 error，前端清理并保留草稿。FAQ 优先，无手选时默认一个角色；主动选 2–4 个才会诊；纯应答词直接澄清不调用模型。候选问句只给本组所带助教，旧无归属候选隔离，标准问法须手工填写并确认才能公开。历史会话仍按组共享。发送成功但终帧未到的网络窗口仍需从历史核对，未实现幂等。
- 规划与进度：显式 Markdown 周标题和列表可规则回退；ZIP 上传后若评估失败，可刷新同一归档；风险标记从指定快照读取，ZIP 活动与 Git 分开。Git 仅接受公开 GitHub HTTPS，无重定向/子模块/本机文件；既有非 GitHub 地址不被改写，需要重新绑定或用 ZIP。任务书与源码明确错配时不写进度分或工期偏差，学生与教师看到待核对；未知、部分匹配和其他静态估计也不能充作完成或成绩。
- 已核验：隔离浏览器覆盖管理员改密、教师编组和分派、组长任务书与审批/源码、助教授权页、组员申请和提醒；375/768/1440，另有移动端断流、停止、重试、手选会诊和重开历史。后端活跃接口契约 60/60，生产防护回归 45 项，前端单测 7、构建和浏览器 2 条。本轮受限克隆器确实读取公开样本；独立合成 Qwen 复测仅支持案例结论。反向审查检验了数据库提交失败、跨组候选、归档中断和模型错配高分不能进入看板。
- 不放行真实课堂：先完成第 8 节 P1；本机 Docker Linux 引擎未连接，PG/容器验证以草稿 PR CI 为准；不把历史实测、模拟模型或构建通过当成真实部署。只有新的授权才可接入真实学生数据、付费或部署。

## 10. 历史记录 · 2026-11-13 第二轮用户体验与核心流程

- 实际分支与范围：在已有 [Draft PR #59](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/59) 续改；#59 base 为 #58 的 b443d3b，原 #59 头为 c908a25；#57 和 #58 在接手时均开放且 CI 绿。未部署、合并、改主线或读取/写入真实演示资料。第一轮权限、ZIP/Git 与证据边界仍保留。
- 学生默认 /home，基于组、任务书、规划和审批状态显示下一步。未分组可重查并提示联系教师；当前组任务按受阻/进行中/待办及日期提示，不能视为个人指派。任务书页优先展示录入；保存后直达规划；只在生成替换版本时确认；历史只读，旧任务书依据明确提示，任务可被聚焦。保留原功能路径。
- 成果与进度：快照先展示发现、建议和行动；分数、工期与算法按需展开。推荐 ZIP，公开 GitHub 收起为备选。上传、评估、读取结果独立反馈；明确失败可重评同一 ZIP，响应未知先读取。错配无进度数；静态分析不执行代码、不证明测试和部署、不作成绩。
- 智导问答：固定可编辑提示按场景排序，专业角色收在高级设置。聊天回执（迁移 0010）与完整一轮同事务，按用户、组与 UUID 隔离；同页重试找回原回复，改文不能复用旧键。刷新或离开仍需到历史；多进程下同键可能调用模型两次，但唯一约束只保存一次。
- 教学与提醒：风险线索、证据待核对、未采集与 FAQ 待审独立呈现；真正未解决风险排序优先。发送后定位精确记录并看聚合已读数；学生只有当前组提醒能跳本组页面，转组仍能读历史提醒。未扩大角色或组权限。
- 证据与下一步：[第二轮用户体验审计](docs/24-第二轮用户流程审计.md) 记录同任务前后步骤、前后截图、五角色浏览器、失败与反向测试。具体 CI 结果看 #59。没有真实用户研究，未重测真实教学质量；真实课程和生产仍 NO-GO，下一轮按第 8 节进入人工评审和发布准备。

## 11. 历史记录 · 2026-11-13 第三轮独立验收

- 入口与安全：先核对 #57–#59 和远端 main `cc51268`。从 #59 `eb92807` 建独立工作树、提 [Draft PR #60](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/60)。本轮只用隔离数据，未动现有账号、数据库、配置、归档和主线，未部署。
- 规划：先固定验收并跑出旧规划被改/删；换版后服务端拒绝旧任务修改、批量、删除和旧审批通过，并阻止以旧任务书生成新规划。组长仍能驳回旧申请，当前规划可写，跨组仍返回 404。
- 评估和教学：ZIP/Git 手动评估以组、发起者和 UUID 保留同一快照回执（迁移 `0011`），中断后从当前页面查原请求，不以组内最新快照冒充。已处置测试缺失线索不因同一归档/目录版本重复评估重开。规则降级只作结构依据，教学看板为「证据待核对」，不因规则低分新建高风险或显示工期偏差。历史数据库记录未重写。
- 聊天：同一标签页刷新或离开再返回，按只读回执打开已保存回复；刷新不会重新提交问题。只保存待对账的 UUID，未提交正文刷新后不恢复；多 worker 保证持久化唯一，不保证模型调用唯一。评估页待对账的键仍为页面内状态。
- 证据：[锁定验收](docs/25-第三轮锁定验收.md)、[独立复验报告](docs/26-第三轮独立复验.md)及其浏览器、数据库和金标链接。CI 验证 PostgreSQL 迁移/回退与隔离并发；本机 Docker Linux 引擎不可用。真实课程与生产均不放行。下一轮按第 8 节推进。

## 12. 历史记录 · 2026-11-13 第四轮前端体验

- [Draft PR #61](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/61) 从 #60 `0e7a440` 建 `feature/ux-first-use`，实现提交 `69b4deb`；#57–#60 接手均开放、CI 绿，远端 main `cc51268`。未合并、未部署、未操作真实数据或服务。
- 组长首页直达任务书空白表单；当前书与折叠历史分开。学生手机和平板有任务、问答和提醒快捷导航；完整导航保留。任务卡明确建议分工，定位时展开说明，失败后可重新读取；组员审批与历史只读不变。
- 教师看板直达编组；管理员账号页直达表格导入，失败按行号解释且可回列表对账。助教导航换成通俗任务名。进度页可在同标签页按用户与组恢复未确认评估，不持久化文件或重新发送；问答入口只预填可编辑问题，不假称模型知道正文或代码。
- 本机 Edge 14 条浏览器回归通过，前端单测 7 项和构建通过。CI 看 #61 Checks。
- [第四轮前端体验记录](docs/27-第四轮前端体验.md) 有基线、五角色、迭代与同宽截图。内部演示 GO；仅适合有陪同的合成数据探索性试用，陌生用户独立试用尚未放行。优先补真机键盘、长对话、助教审核/人设版本和任务书草稿跨刷新；真实教学与生产仍 NO-GO。

## 13. 历史记录 · 2026-11-13 第五轮真实项目体验

- 远端 main `cc51268`，#57–#61 接手时均开放、CI 绿；由 #61 `647dc6f` 建 `feature/real-project-ux`，[Draft PR #62](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/62)，核心实现 `bb1f89f`。保留主线、生产、真实数据库、账号和归档。报告见 [第五轮真实项目体验](docs/28-第五轮真实项目体验.md)；原始截图仅留本机 `outputs/zhidao-round-five-evidence`（本轮工作树所在任务目录，和 work/ 并列），不随 PR 上传。
- 第 6 节原库实际读到 G01/G02/G03；只读备份出副本，迁移 0009→0011，2 份 ZIP 哈希与原件匹配。原有 8 版任务书、4 版规划/34 任务、7 评估、2 风险、10 会话/35 消息，原无提醒。副本五角色实走：G02 长任务书导入 10,994 字符/审批/规划换版，G03 版本来源和重新上传公开 ZIP，教师风险到三人收件/一人已读，助教资料，管理员移动账号。G02 已选项被筛掉时仍明确显示选择数量，批量更新仅影响选中项。
- 任务书独立目录阅读器、规划搜索/状态/里程碑筛选、评估版本及来源、教学列表、移动账号和长消息阅读定位已经实现；角色及数据契约未变。真实 Qwen3-8B 用独立公开材料库实测流式、代码块/表格、多轮、会诊、停止后查回及模拟弱网；原库内容未发送。测试报告区分演示资料、真实模型、合成故障和真人研究。
- 内部演示 GO。独立陌生用户试用、受控课程及生产未放行。优先：真机键盘与读屏、长表格与教务复杂流程、草稿刷新恢复、教师独立教学评价。详细缺口及 CI 以 #62 为准。

## 14. 最近一轮 · 2026-11-13 发布候选

- #57–#62 均开放，原分支 CI 已绿；#58→#62 顺序完整，#57 的 README 已纳入且交接已取代。从 #62 头 `91a110a` 建 `release/zhidao-rc`，用 [整合 Draft PR #63](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/63) 对 main。固定实现及验收 SHA `2c0c0dabe99e5e95b429c1cdfdf0b7bd22ba1a52`；其后只补交付文档。留存原 PR；未经授权不合并、不推送 main、不部署。
- 第六轮只修关键缺口：任务书同标签页草稿（账号/组隔离，手动退出清除）；当前任务单项和批量校验版本（旧表单 409，不静默覆盖）；助教可用旧提示词内容创建新版本，保留历史。无新迁移。真机、Safari、读屏、多进程模型调用不承诺。
- 用 `api/scripts/serve_rc_demo.py` 只读复制原库，副本迁移至 0011。真实 Vue/Edge/FastAPI 走查 G02 长任务书、草稿恢复、审批和规划版本，G03 ZIP/Git 历史，教师提醒、学生已读、助教 FAQ 公开发布及人设回退、管理员导入失败与纠正。隔离副本内的候选 FAQ 和错误导入是合成操作；原库和原归档保留。候选 CI 通过，含独立 PG 迁移与回退 72 项、并发 29 项；副本重启后 G01 和 G02 历史、新版均保留，G03 重传同一 ZIP 复用归档，规则回退只标待核对。记录在 [发布候选报告](docs/29-发布候选.md)。
- 合成金标经真实 Qwen3-8B 流式复验；能否正确描述测试、错配和会诊仍存在教学缺陷，待教师盲评。真实演示、合成故障、真实模型、真人评审的证据分开；本轮无真人评审。
- 放行：陪同式本地内部演示 GO，受控课堂与正式生产 NO-GO；门槛见报告。不再做非必要的功能和视觉改造。

## 15. 最近一轮 · 2026-11-13 RC 登录与首次体验入口

- **基线与交付边界**：从 `origin/release/zhidao-rc` 的 `0faaaff` 建独立工作树，不碰已有 release 工作树中的未提交交接。必要修复提交到 PR #63 的候选头；未合并 main、未公开部署、未关闭 #58–#62。原数据库只通过 SQLite 备份接口只读复制，未重置原账号、归档或配置。
- **问题与实现**：正式构建原先只有账号/密码，演示说明又仅存在于开发模式。现在登录页始终显示“如何获得账号？”，说明账号由课程管理员统一开通、需提供学号/工号与课程信息、不开放匿名注册。隔离构建由后端 `GET /auth/entry-options` 返回五角色入口；`POST /auth/demo-login` 同时校验 `APP_ENV=test`、`DEMO_LOGIN_ENABLED=true`、本机回环来源、固定账号角色和组长身份，不向前端发口令。生产配置出现演示开关会拒绝启动，生产 overlay 显式关闭；`serve_rc_demo.py` 仅在副本上生成随机口令并关闭首登改密。
- **角色入口**：管理员 `admin` → `/admin/users`；教师 `teacher001` → `/admin/dashboard`；助教 `ta001` → `/admin/my-teams`；G02 组长 `stu201` 与组员 `stu202` → `/home`。五者均可写入隔离副本；组员权限最小，建议先浏览，当前没有独立只读角色。
- **登录体验**：失败提示会解释如何核对账号和联系管理员；首次登录弹窗说明原密码用途、12 位/8 种不同字符要求和旧凭证失效，完成后直接进入角色工作区。在线申请入口可用 `ACCOUNT_REQUEST_URL` 配置为 HTTPS 或 `mailto:`。详细操作见 [登录与隔离内测使用说明](docs/30-登录与内测使用.md)。
- **实际隔离实例**：最新生产构建可从 `http://127.0.0.1:18251` 本机访问，后端 `127.0.0.1:18250`；仅回环，不是局域网/公网。数据库副本在 `C:/Users/老猫/Documents/deepseek-harness/default-workspace/rc-login-demo-20261113/`，随机口令文件已收紧为当前 Windows 用户可读。一键角色入口无需读取口令。
- **验证**：新增登录入口后端回归 30 项；`verify_endpoints` 活跃接口 63/63，`smoke_release` 46/46；前端 7 个单测和生产构建通过；Edge 17 条浏览器回归通过。另对最新生产构建实走五角色、落地页、退出后重进、手机登录页、账号说明、错误提示、首次改密和新密码重登，无页面脚本错误。关闭演示开关后同一构建隐藏入口，演示接口 404；构建产物不含公开示例密码、五角色用户名或测试口令。截图与浏览器结果在 `C:/Users/老猫/Documents/deepseek-harness/default-workspace/rc-login-evidence/`。GitHub 未自动为新同步 push 建立 PR run，因此 CI 增加 `workflow_dispatch` 入口，并用它复跑同一候选头。
- **未验证/下一步**：尚未提供局域网或公网地址，未验证真实课程账号发放、短信/邮件申请、Safari、读屏和真人无障碍评审。隔离实例已通过显式 live-model 接入 Qwen。PR #63 仍保持 Draft，等待用户实际登录确认和后续放行决定；未经授权不合并 main、不公开部署。

## 16. 2026-11-13 隔离演示聊天失败诊断（已由第 17 节解决）

- **现象**：内测用户在 `/chat` 提问后看到“AI 助教未完成回复，本轮未保存”。该文案由 `agent_runtime.py` 的统一 `LLMError` 分支生成，不代表前端恢复、聊天回执或数据库保存逻辑失败。
- **直接原因**：当前隔离实例 `GET /admin/model` 返回 `{"local":false,"model":"deepseek-chat","configured":false}`，且 Qwen 隧道 `127.0.0.1:9002` 没有监听。提问进入模型阶段后，网关因没有本地模型开关且 API Key 为空而抛出 `LLM_UNCONFIGURED`；后端日志对应记录为“对话未完成：LLMError”。
- **配置来源**：`serve_rc_demo.py` 为保护隔离副本明确设置 `LLM_LOCAL=false`、`DEEPSEEK_API_KEY=""`。这是有意的“无实时模型”演示配置，不是意外端口或登录故障；已保存的聊天、任务书和进度仍可浏览，新的 AI 回答和需要实时模型的规划/评估会失败或走各自规定的回退。
- **本轮边界**：未启动 9002、未修改模型配置、未重置数据库、未改业务代码。若后续需要完整实时问答，应另建获准的 Qwen 合成测试通道，并为隔离演示增加显式 live-model 开关；不要直接复用真实学生数据或把口令/密钥写入页面、日志。

## 17. 2026-11-13 隔离演示接入服务器 Qwen

- **隧道**：使用现有免密 SSH 配置连接 `222.199.207.10:60042`，建立 `127.0.0.1:9002 → 服务器 127.0.0.1:9002` 的持久转发；服务器 hostname 为 `g02`，vLLM 提供 `Qwen3-8B`。用户提供的密码未写入文件、命令日志或交接。
- **启动方式**：`serve_rc_demo.py` 新增显式 `--live-model`，只在该参数存在时设置 `LLM_LOCAL=true`、回环 `http://127.0.0.1:9002/v1`、模型 `Qwen3-8B`；默认启动仍关闭实时模型。可用 `ZHIDAO_DEMO_MODEL_BASE_URL/NAME/KEY` 临时覆盖，不读取或泄露真实账号数据库。
- **实际结果**：隔离后端以 `--resume --live-model` 重启，`GET /admin/model` 返回 `local=true, configured=true, model=Qwen3-8B`。直接调用与 Edge `/chat` 均收到 `meta → deltas → done` 并成功保存；此前“AI 助教未完成回复”消失。
- **当前入口**：`http://127.0.0.1:18251`，仅本机回环。Qwen 隧道断开时真实问答会再次失败，但不影响登录、历史、任务书和已保存进度。
- **验证与边界**：本轮真实调用使用隔离副本中的演示材料，没有发送原库外的新学生资料；没有改 main、没有公开部署，也没有改变生产环境模型默认值。PR #63 保持 Draft。

## 18. 2026-11-13 服务器 Z3 离线 venv 部署

- **部署位置**：`g02:/home/zhangjiacheng/ai_education/z3`。服务器为 Ubuntu 24.04、Python 3.12、125 GiB 内存；没有 Node、Nginx 或 PostgreSQL 客户端，且无外网。
- **包与依赖**：本地从候选提交 `631b3c9` 生成约 32 MB 离线包，包含 `api/`、预构建 `web/dist`、隔离 SQLite/归档副本和 Linux/CPython 3.12 离线 wheel。上传包 SHA-256 `bbb2b56cae6bb433f92b4fce159a834cac5258159b544585c9efb7345318a86c`，本地/服务器一致；随后补充了首次安装漏下的 Linux `uvloop` wheel。
- **运行结构**：新增 `api/z3_app.py` 在同一 FastAPI 进程内提供 API、SSE 和 SPA；新增 `deploy/linux-z3/` 的 start/stop/config/DEPLOY。应用只监听 `127.0.0.1:18003`，无需 Docker、Node、Nginx 或数据库服务。
- **模型**：配置直接使用服务器本机 `http://127.0.0.1:9002/v1` 的 `Qwen3-8B`；`8000` 实测不是 OpenAI 兼容入口，已避开。服务器离线不影响本机 vLLM 回环调用。
- **客户端访问**：当前电脑已建立 `127.0.0.1:5189 → 服务器 127.0.0.1:18003` 隧道，可打开 `http://127.0.0.1:5189`。Z3 未对公网绑定端口。
- **验证**：服务器上离线安装成功，`/health`、`/login`、五角色入口、管理员模型状态均通过；真实 SSE 返回 `meta → deltas → done` 并保存。经 `5189` 隧道用 Edge 实际登录、提问和看到回答，无页面脚本错误。
- **数据与边界**：Z3 使用独立 `data/zhidao.db` 和归档副本，不写本机原库。服务器无 Git 运行时且外网断开，因此 Git 仓库实时克隆轨不可用，应使用 ZIP 轨或后续提供离线 Git；本机启动服务未停。PR #63 保持 Draft，未合并 main。

## 19. 最近一轮 · 2026-11-13 Z3 最终演示验收

- **基线和交付**：远端 main 为 `f267ee6`，未修改。按任务继续 [Draft PR #63](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/63)，从候选 `ffbe7d2` 开始。Z3 正在运行应用版本 `5a578b9`；通过服务端版本标记、实际返回首页哈希、三处后端文件哈希和浏览器核对。入口 `http://127.0.0.1:5189` 经本机 SSH 隧道到 Z3 `127.0.0.1:18003`；没有公网访问。
- **首页与全站**：五角色一键入口保留，显示为演示账号，仍由后端决定是否开放并验证身份；普通登录、帮助、首次改密保留。统一各角色界面，清除部署说明，补无权限和未找到页。GitHub 不可用时提示 ZIP 替代，保留历史 Git 证据；回执仍校验来源。管理员用量、日志以中文业务项展示，保留真实失败和状态未知。
- **实际验收**：Z3 前后各 37 个角色与路由组合，390/768/1440 px 各一轮，共 222 张截图；浏览器完成五角色登录、G01–G03 教学详情、G02 长任务书和规划、ZIP 评估 #8（真实模型）、Qwen 流式问答（含表格与代码、从历史查回）、助教真实试问、教师发提醒给 3 人、组员已读后教师看见 1/3。63 个活跃接口、7 个前端单测、生产构建、隔离浏览器回归、70 项进度测试通过；线上核对 GitHub 503、来源冲突 409 与同来源回执 200。前后端 [CI](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/actions/runs/43404416821) 对前端部署基线 `f52e705` 已通过；最终头以 #63 Checks 为准。
- **数据和回滚**：账号、编组、任务书、规划、档案、风险与助教配置逐行比较一致；归档和配置哈希不变。只新增演示评估、问答及提醒记录。服务器备份在 `~/ai_education/z3-before-ui-XKaPuk3w`，含旧代码、构建、归档和通过完整性检查的 SQLite 副本。回滚脚本为该目录的 `rollback-ui.sh`，只切换应用文件，保留现有数据库；已检查语法，未对运行实例执行回滚。详细矩阵与截图仅在本机 `C:/Users/老猫/Documents/ChatGPT/智导/Z3-演示验收/演示验收报告.md`。
- **下一步**：冻结演示版；展示前核对本机隧道和 `/health`。使用 ZIP 演示源码分析；暂无 GitHub 现场刷新，未做手机真机或公网/正式课程验收。保持 PR Draft 与主分支不动。

## 20. 2026-11-13 队友本机复现与主线整合

- 合并前的 main 为 `f267ee6`；演示交付由 [Draft PR #63](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/63) 的 `release/zhidao-rc`。整合到 main 后，队友直接从 main 获取，不需要分支切换。Z3 实例不在本次变更范围。
- 新成员按 [队友本机复现](docs/31-队友本机复现.md) 从候选分支启动。独立空库通过系统 API 导入 AI26A–D、任务书、规划、任务申请、ZIP、提醒与 FAQ，五角色快捷入口保留。账号随机口令和数据库只在指定的本机目录生成；不复制服务器库、原始模型回答或报告原件。
- Windows 上从空目录完成 SQLite 迁移和四组导入，实际 HTTP 核对健康页、前端登录页、五种快捷登录、AI26C1 普通登录和教师端四组数据；以同目录重启后复核相同内容，Node 22 前端构建通过。默认不联网调用模型；队友如有本机模型，可自行运行 AI26C 会诊。未核实具体队友的 GitHub 权限、其他操作系统或其本机模型。

## 21. 最近一轮 · 2026-12-02 腾讯云部署准备

- 用户要求将智导部署到腾讯云，类似 `eclipsay.zaneclipse.com`。读取当前远端 main `ea39ec3`，其 [CI](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/actions/runs/43433817857) 成功；保留两个旧 checkout、开发数据库与学院服务器配置，在资料目录 `work/zhidao-tencent/` 建独立工作树。
- 新增根 Dockerfile、严格的构建输入白名单、`deploy/tencent-cloud/` 生产启动脚本与环境模板、[腾讯云部署说明](docs/32-腾讯云部署.md)。镜像构建 Vue，并复用现有 `z3_app.py` 同源提供前端/API/SSE；单 worker、非 root、生产初始化，默认关闭隔离免密演示和每日调度。未重写业务逻辑。
- 前端 npm ci、7项单测与生产构建通过。本机 Docker Linux 引擎未运行，新增 GitHub Linux 容器构建与生产启动验收，结果以本分支 Checks 为准；不把前端构建当作容器或公网验收。
- EclipSay 的现有方案为 EdgeOne + CloudBase，不能把智导的 Python 与持久化后端当静态页发布。正式云资源需独立 PostgreSQL 与持久归档，云端模型须实际可达；不复制学院 SSH 私钥、不把本机隧道作为正式模型接口。具体服务类型、挂载、费用、域名/证书待登录后核对。
- 腾讯云控制台与CloudBase CLI授权均过期；Edge已打开官方微信扫码登录。没有创建云资源、使用付费API、改DNS、导入开发数据或修改EclipSay。下一步：用户登录后盘点可复用资源，完成平台配置、部署、实际HTTPS/登录/持久化/真实模型SSE验收，再接域名。

## 22. 2026-12-06 仓库说明与部署整合

- 基于远程 main 的 ea39ec3 整合 PR #65 的 350974e；保留原提交。README 补产品、架构、本机运行、实测边界和分工，复用仓库中的示例截图。
- Windows 用全新 SQLite 启动，导入四组示例，登录页和健康接口均返回 200；Node 22 下七项前端单测和生产构建通过。PR #65 的 Linux 容器启动检查通过；本机未运行 Docker 或真实模型。
- 腾讯云部署示例的连接串、签名密钥及密码留空，由部署平台注入。历史分卷、历史数据和其他工作树里的未提交改动未纳入本次变更。
