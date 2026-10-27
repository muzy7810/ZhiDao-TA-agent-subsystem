# 智导 · 多智能体智能助教子系统

> 《人工智能原理》上机教学课题 Z-03 · 给每个课题组配一个全天候在线、八种专业视角的虚拟研发团队
> 当前开发阶段 **v0.4.0-dev** · 学生 / 助教 / 教师 / 管理员四类角色
>
> **2026-10-27 Agent交接入口：[AGENT_HANDOFF.md](AGENT_HANDOFF.md)**。包含当前功能、GitHub基线、本机位置、启动/测试、临时演示恢复和剩余限制；无需历史会话。旧演示网址已失效，交接时Docker及本机服务未启动。
>
> 2026-10-24：补齐风险跟进、每日源码快照与站内提醒；当前验证见docs/18和对应CI。开发阶段编号不等于API/package版本（仍为0.1.0），不是完成百分比。
> 2026-10-25：完成认证、导入和源码证据的对抗审查；修复记录、公开课程项目实测与验证边界见[docs/19](docs/19-对抗审查与真实源码验收.md)。
> 2026-10-25：统一四端18个页面组件、手机布局和附属表单；清单、截图与验收边界见[docs/20](docs/20-前端统一优化与验收.md)。

## 功能全景（截至 v0.4.0-dev）

| 模块 | 能力 |
|---|---|
| 🤖 多智能体问答 | 调度者路由（指定角色 → 关键词词典 → 短追问保持 → LLM 分类 → 上轮角色/默认角色兜底），8 种专业角色人设卡，SSE 流式输出，定向咨询 |
| ❓ FAQ 共性闭环 | 普通问答先用字符 bigram Jaccard 匹配已审核题库，命中直答（本次直答不调用 LLM）→ 未命中自动沉淀候选 → 助教审核入库 → 全组复用 |
| 👥 课题组管理 | Excel 批量建组、成员与技能标签；生产先由管理员建账号，教师再分组；开发保留演示自动建号 |
| 📋 任务书与规划 | PDF/DOCX/MD/TXT导入与多版本→按任务书全部周计划生成规划→看板批量操作及组长审批 |
| 📈 进度感知 | 源码 ZIP 版本上传、项目工期、规则+LLM 融合评估、Python/Notebook静态证据与建议、每日定时和手动快照、不可变历史；无模型时明确回退规则 |
| 👨‍🏫 教师端 | 全局进度看板（红黄绿及估算口径图例）、FAQ 热点统计、教学编组、风险跟进与组提醒 |
| 🧑‍🏫 助教端 | 所带组跟进、FAQ 候选审核与维护及待审导航徽标、人设卡版本管理 + 试问调试、风险跟进与组提醒 |
| 💬 会诊模式 | 勾选多个角色分段作答 + 调度者汇总，历史会话完整还原 |
| 🔍 会话检索 | 历史会话按标题 / 消息内容关键词检索（限本组） |
| 📊 用量统计 | 管理员查看按问答消息口径聚合的调用/Token、用户规模与表行数；不等同于供应商全量账单 |

风险、调度与提醒的实现规则和完整验收记录见[docs/18](docs/18-功能补齐与任务书验收.md)。管理员独立管理账号、批量建号、审计与服务用量；学生可查看个人提醒及未读状态。

### 使用边界

- 八个专业角色为产品、项目管理、前端、后端、算法、测试、UI、部署运维，另有调度者人设；通过角色提示词、路由与会诊编排提供建议，不自动执行代码修改或部署。
- FAQ 当前采用字符相似度匹配，不是向量检索/RAG；embedding 语义路由尚未实现。普通问答与会诊是不同链路，不将普通问答的 FAQ 命中行为推及全部请求。
- 会话与检索以课题组为访问边界，支持同组共享历史；不是每个学生独占的私密聊天。
- 新进度入口采用本地源码 ZIP，旧 Git 快照保留。估计值来自静态结构、任务自报与模型判断，没有执行上传的代码，不能证明测试通过或部署成功。工期只作线性参考。详见 [集成记录](docs/16-进度交付集成记录.md)。
- 人设管理导航、路由和接口均仅助教开放；用量统计页仅管理员可见。

## 快速启动

Docker 路径需要 Docker Compose；免 Docker 开发建议 Python 3.11、Node.js 22（与 CI 一致）。当前 ZIP 进度入口不依赖服务端 Git；历史 Git 分析脚本和外部仓库验收脚本另需 Git 可执行文件。下方基础Compose用于开发；正式部署使用[docs/09](docs/09-部署手册.md)的生产模式，不能将开发默认账号直接公开。


```bash
# 1. 配置密钥（Key 不进 Git）
copy .env.example .env        # 填入 DEEPSEEK_API_KEY

# 2. 一键启动（api 容器自动执行数据库迁移 + 种子数据）
docker compose up -d --build

# 3. 访问
#    前端     http://localhost:8080
#    API 文档 http://localhost:8000/docs
```

本地开发（免 Docker / 免 PostgreSQL，以下为 Windows CMD，详见 [docs/04-环境说明](docs/04-环境说明.md)）：

Docker Compose 从根目录 `.env` 注入配置；本地 Python 进程自动加载的是 `api/.env`。免 Docker 时将根目录模板复制为 `api/.env` 并填写密钥，或在启动进程中显式设置环境变量。SQLite 目录需预先创建。

```bat
cd api
pip install -r requirements.txt
if not exist dev_data mkdir dev_data
set DATABASE_URL=sqlite:///./dev_data/dev.db
alembic upgrade head && python -m app.seeds.seed
uvicorn app.main:app --reload --port 8000
```

另开一个终端，从仓库根目录启动前端：

```bash
cd web
npm ci
npm run dev
```

开发前端地址为 `http://localhost:5173`。

### 配置说明

- `DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL / DEEPSEEK_MODEL`：问答、规划与进度分析使用的模型服务。
- `SECRET_KEY`：部署时配置至少32字节的随机稳定签名密钥。开发环境缺失或不安全时会改用进程内随机密钥，重启后需重新登录；生产环境配置不安全则拒绝启动。部署保持单API worker。`CORS_ORIGINS` 按实际前端地址配置。
- Compose 的数据库账号、映射端口由根目录环境文件配置；本地 SQLite 通过 `DATABASE_URL` 指定。
- 无 LLM Key 仍可运行无需模型的管理操作与冒烟测试；AI 对话/规划不可视为可用，进度分析可回退规则层。

## 演示账号

种子数据包含 `stu101`（第 1 组组长）、`ta001`（带 G01/G02）、`teacher001` 和 `admin`，用于本地演示。初始化逻辑见 `api/app/seeds/seed.py`；登录信息请在受控本地环境查阅，不在 README 重复列出密码。

开发环境Excel导入的新学生首登强制改密；种子演示学生不强制改密，种子管理员首登强制改密。生产只初始化自定义管理员和人设卡，不创建演示组，拒绝遗留公开密码；教师导入不会生成可猜测初始密码。初始化不能用于推断已有实例的当前密码。参见 [部署手册](docs/09-部署手册.md)。

## 技术架构

前端 Vue3 + Element Plus；后端 FastAPI + SQLAlchemy + Alembic + PostgreSQL（开发可用 SQLite）；LLM 走 DeepSeek（OpenAI 兼容，密钥仅经环境变量注入）；问答链路为「FAQ 题库比对 → 调度者路由（指定角色/L1 词典/短追问保持/L3 LLM/兜底）→ 角色人设卡 + 流式生成 → 落库与沉淀」。

### 源码入口

| 路径 | 内容 |
|---|---|
| `api/app/api/` | 登录、课题组、任务书/规划、问答、FAQ、人设、看板、进度与用量接口 |
| `api/app/services/agent_runtime.py`、`router.py` | SSE 问答、会诊与角色路由 |
| `api/app/services/faq_matcher.py` | FAQ 匹配与候选沉淀 |
| `api/app/services/progress/analyzer.py` | Git 特征提取与进度估计 |
| `api/app/models/`、`api/alembic/` | 数据模型与迁移 |
| `web/src/views/`、`web/src/router/` | 四类角色页面与路由权限 |

## 构建与验证

从仓库根目录执行后端检查（先安装 `api/requirements.txt` 与 ruff）：

```bash
ruff check api/app api/scripts
python api/scripts/smoke_api.py
python api/scripts/smoke_progress.py
python api/scripts/smoke_workflows.py
python api/scripts/smoke_roles.py
python api/scripts/smoke_guidance.py
python api/scripts/smoke_taskbooks.py
python api/scripts/smoke_adversarial.py
python api/scripts/verify_endpoints.py --report api-contract-report.json
python api/scripts/smoke_release.py
```

前端在 `web` 目录执行：

```bash
npm ci
npm test
npm run build
```

CI 使用 Python 3.11 / Node.js 22，运行后端lint、七组隔离套件与59个活跃接口成功契约、生产安全、PostgreSQL迁移及并发检查和前端构建。`verify_endpoints.py`已经运行七套件，通常不必与上方单套件命令重复执行。SQLite 冒烟不要求 PostgreSQL 或真实 LLM Key，不能替代真实 AI 服务、生产 Compose 或真机交互验收。外部源码的真实模型验收需手动运行 `api/scripts/audit_student_projects.py`，参数及边界见docs/19。历史验证以对应提交和环境为准。

## 团队协作（新成员从这里开始）

1. 读 [docs/08-新成员对接说明.md](docs/08-新成员对接说明.md)（clone/环境/工作流，10 分钟上手）
2. 读 [docs/01-协作开发规范.md](docs/01-协作开发规范.md)（分支/commit/PR 规则）
3. 到 **Issues** 领任务：每个任务有编号、验收标准、负责人；进度同时核对Issue、已合并PR和验证记录，避免事项状态滞后造成误判

> **AI Agent 接手本项目**：直接读 [AGENT_HANDOFF.md](AGENT_HANDOFF.md)，再按其中顺序查阅部署、职责和验收文档。旧docs/12已转向新入口；docs/13保留历史规划，不能继续当成当前待办。

## 文档导航

| 文档 | 内容 |
|---|---|
| [docs/01-协作开发规范](docs/01-协作开发规范.md) | 分支模型、commit/PR 规则、审核清单、版本回溯 |
| [docs/02-API对接规范](docs/02-API对接规范.md) | 接口契约、错误格式、SSE 事件、新增接口步骤 |
| [docs/03-数据库规约](docs/03-数据库规约.md) | 迁移流程、红线、表属主地图 |
| [docs/04-环境说明](docs/04-环境说明.md) | dev / staging / prod 三环境跑法 |
| [docs/05-代码感知任务书](docs/05-代码感知模块任务书.md) | 已完成（历史参考） |
| [docs/06-风险与定时任务任务书](docs/06-风险与定时任务任务书.md) | 历史任务书，当前实现与规则见docs/18 |
| [docs/07-问题清单与优先级](docs/07-问题清单与优先级.md) | v0.3.2 时期问题快照（已被 docs/13 取代） |
| [docs/08-新成员对接说明](docs/08-新成员对接说明.md) | 新成员 30 分钟上手 |
| [docs/09-部署手册](docs/09-部署手册.md) / [docs/10-演示脚本](docs/10-演示脚本.md) / [docs/11-功能对照表](docs/11-功能对照表.md) | 交付三件套（部署/演示/对照） |
| [AGENT_HANDOFF.md](AGENT_HANDOFF.md) / [docs/12](docs/12-Agent交接总纲.md) | **当前AI Agent无上下文接手入口（2026-10-27）** |
| [docs/13-剩余任务与优化规划](docs/13-剩余任务与优化规划.md) | 历史规划；当前完成项与剩余事项以AGENT_HANDOFF为准 |
| [docs/14-P0联调审核准备](docs/14-P0联调审核准备.md) | 等待期分工、规格疑点与联调验收场景（待审，不替代 docs/06） |

协作采用文档分支 → PR → 检查与审核 → squash 合入 main；CI 通过作为合并前提。测试数量是历史基线，不视为本次更新的实跑结果。


## 当前角色职责（2026-10-23）

教师负责全班总览、共性问题统计与教学编组；助教负责所带组指导、FAQ审核和人设试问；管理员负责账号、审计与服务用量。教师/助教的课题组详情只读，学生继续维护本组基线与任务。详细边界和当前验收记录见[docs/17](docs/17-各端职责与验收.md)，进度交付理解见[docs/16](docs/16-进度交付集成记录.md)。

定时任务默认北京时间02:00，仅在服务运行时执行；部署单API worker。SCHEDULER_ENABLED与SNAPSHOT_CRON_HOUR可配，管理员可查看实际运行状态。
