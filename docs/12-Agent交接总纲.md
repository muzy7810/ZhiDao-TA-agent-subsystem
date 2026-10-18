# 12 · AI Agent 交接总纲（无上下文开工指南）

> **写给接手本项目的前任主负责之 AI Agent**：你不需要任何历史会话上下文，本文档 + docs/13（剩余任务规划）就是你的全部起点。
> 移交人：原主负责（页面/整合/协调角色）· 移交日期：2026-10-18 · 基线：main 最新（含 PR #22–#28）
> **你的第一件事**：读完本文档第 1、2 节 → 按 docs/13 的执行顺序开工。不要跳过第 5 节铁律。

---

## 1. 项目是什么（60 秒版）

高校《人工智能原理》上机教学课题 Z-03：**给每个课题组配一个全天候在线、八种专业视角的虚拟研发团队**。

- 学生按课题组向 8 种专业角色（+1 调度者）提问；调度者自动路由（L1 关键词词典 → L3 LLM 分类 → 多轮保持同一角色），携带角色人设卡调 DeepSeek 流式作答
- 提问先查 FAQ 题库（字符相似度 ≥0.6 命中直答，**零 LLM 成本**）→ 未命中自动沉淀候选队列 → 助教审核入库全组复用
- 系统还能感知 Git 仓库进度：绑定组仓库 → 近 7 天特征提取 → 规则+LLM 融合判定进度 → 快照历史与趋势
- 四个角色端：学生 / 助教 / 教师 / 管理员；前端 Vue3 + Element Plus，后端 FastAPI + SQLAlchemy + Alembic + PostgreSQL（开发可用 SQLite）

**自动化保障**：`smoke_api.py`（143 项）+ `smoke_progress.py`（18 项）共 **161 项冒烟**（2026-10-18 复跑），CI 对每个 PR / main push 自动跑 lint + 冒烟 + 前端构建。**CI 红 = 不许合并，没有例外。**

## 2. 当前状态快照（截至 2026-10-18）

版本线：`v0.1.0 对话骨架 → v0.2.0 Excel建组 → v0.3.0 任务书/规划/看板 → v0.3.1 代码感知 → v0.3.2 FAQ闭环+教师助教端 → v0.3.2+（#22–#28，建议打 tag v0.4.0）`

**已全部完成并合入 main（不要重做）**：

| 能力 | PR | 关键文件 |
|---|---|---|
| 多智能体对话（调度路由 + 9 人设卡 + SSE） | 早期 | `api/app/services/agent_runtime.py`、`router.py` |
| FAQ 闭环（命中直答/候选沉淀/助教审核） | 早期 | `app/services/faq_matcher.py`、`app/api/faq.py` |
| Excel 建组（自动建号+首登强制改密） | 早期 | `app/api/teams.py`、`services/team_import.py` |
| 任务书多版本 + AI 生成规划 + 看板 | 早期 | `app/api/plans.py`、`services/plan_generator.py` |
| 代码感知（Git 特征/快照/进度页） | #6/#7 | `app/api/progress.py`、`services/progress/analyzer.py` |
| 教师任务书只读查看 + FAQ 角色分流 + 助教双指标卡 | #22 | `app/api/plans.py`、`web/src/views/Manage.vue` |
| 学生报错话术用户化 + 四页骨架屏 + /progress 路由补全 | #23 | `web/src/views/*` |
| **会诊模式**（多角色勾选分段作答+调度者汇总+历史还原） | #24 | `app/services/agent_runtime.py`、`web/src/views/Chat.vue` |
| **人设卡管理 + 试问调试**（导航仅助教显示；路由和后端也允许教师） | #25 | `app/api/personas.py`、`web/src/views/PersonaAdmin.vue` |
| 交付文档三件套 + 登录页演示账号折叠 + .env.prod | #26 | `docs/09/10/11`、`web/src/views/Login.vue` |
| 历史会话关键词检索（标题+消息内容，限本组） | #27 | `app/api/sessions.py`、`Chat.vue` |
| 管理员 LLM 用量统计页 | #28 | `app/api/admin.py`、`web/src/views/AdminStats.vue` |
| Docker Compose 生产部署实跑（修 5 个启动阻断问题） | #14 对应 PR | `docker-compose.yml`、`docs/09-部署手册.md` |

**唯一剩余的大块（OPEN Issues，P0 后端与提醒全栈）**：

| Issue | 内容 | 里程碑 | 负责人 |
|---|---|---|---|
| #10 | 风险规则引擎 + 风险列表接口 | docs/06 M1 | lingbojiang（待提交；用户确认暂时无法提交，不能据此认定未动工） |
| #19 | 每日定时快照与风险扫描（APScheduler） | docs/06 M2 | 同上 |
| #16 | 站内提醒（notification 表 + 全栈，**含前端页面**） | docs/06 M3 | 同上 |

交接时粗估整体进度约 **85%**，不是按工时或验收项权重计算的精确值。任务书、白名单、验收标准全部在 [docs/06-风险与定时任务任务书.md](06-风险与定时任务任务书.md)，**数值与规则不得自行发挥**。规格疑点与待审方案见 [docs/14-P0联调审核准备](14-P0联调审核准备.md)，后者不替代任务书。

## 3. 30 分钟开工路径

1. **clone / 同步**：`git clone https://github.com/muzy7810/ZhiDao-TA-agent-subsystem.git`（已 clone 则 `git checkout main && git pull`）
2. **读文档**（按序）：本篇 → [docs/13-剩余任务与优化规划](13-剩余任务与优化规划.md) → [docs/01-协作开发规范](01-协作开发规范.md) → 动手改代码前再读 [docs/02-API对接规范](02-API对接规范.md)、[docs/03-数据库规约](03-数据库规约.md)
3. **起 dev 环境**（本机免 Docker 路线，SQLite 即可）：

```bash
cd api && pip install -r requirements.txt
set DATABASE_URL=sqlite:///./dev_data/dev.db
alembic upgrade head && python -m app.seeds.seed
uvicorn app.main:app --reload --port 8000

# 另开终端
cd web && npm install && npm run dev   # http://localhost:5173
```

4. **验证基线**：`teacher001 / Teacher@123` 登录看到全局看板 → 通过 FAQ 管理页准备一条 confirmed 测试问答（种子不含 FAQ）→ `stu101 / Stu@1234` 重问命中 FAQ 直答 → 控制台无未捕获报错。基线不通先修环境，不要带病开发。
5. **跑冒烟确认全绿**：`python api/scripts/smoke_api.py` + `python api/scripts/smoke_progress.py`
6. **到 GitHub Issues 看三个 P0 的最新状态**，按 docs/13 的决策树决定动工方式。

## 4. 环境速查

### 4.1 通用（任何机器）

| 项 | 值 |
|---|---|
| 仓库 | `https://github.com/muzy7810/ZhiDao-TA-agent-subsystem`（私有） |
| Python | 3.11+（CI 用 3.11） |
| Node | 20.x |
| LLM Key | DeepSeek，OpenAI 兼容；**只经环境变量注入，永不进 Git** |
| dev 前端 | localhost:5173（被占用用 `npm run dev -- --port 5174`） |
| dev API | localhost:8000（文档 /docs） |
| 生产（compose） | 前端 8080 / API 8000；**容器读根目录 `.env`，本地开发读 `api/.env`，两文件独立** |

### 4.2 本机特有（Windows，若你在原机器上工作）

| 项 | 值 |
|---|---|
| 仓库本地路径 | `C:\Users\老猫\Desktop\多智能体子系统项目` |
| git | `C:\Users\老猫\PortableGit\cmd\git.exe`（不在默认 PATH） |
| node/npm | `C:\Users\老猫\node20\node-v20.18.1-win-x64`（不在默认 PATH） |
| 代理 | push / gh 操作需 `HTTP(S)_PROXY=http://127.0.0.1:7890`（git/gh **不读** IE 代理） |
| git 身份 | 仓库级配置一次：`git config user.name "zhidao-dev"`、`git config user.email "zhidao-dev@local"` |
| Docker | Docker Desktop（WSL2 后端，daemon.json 已配国内镜像加速），已实跑通过 |
| PowerShell | 5.x，**不支持 `&&`/`||` 连接符，用 `;`** |

### 4.3 演示账号

| 账号 | 密码 | 角色 |
|---|---|---|
| stu101 | Stu@1234 | 学生（第 1 组组长） |
| ta001 | Ta@123456 | 助教（带 G01/G02） |
| teacher001 | Teacher@123 | 教师 |
| admin | Admin@123456 | 管理员（首登强制改密） |

Excel 导入的新学生首登强制改密，种子演示学生不强制；管理员首登强制改密。登录页演示账号已做折叠展示（#26）。

## 5. 工程铁律（违反 = 事故）

1. **main 受保护**：一切改动走 feature 分支 + PR + Squash merge；禁止直推、禁止 force push；CI 红不许合并
2. **文件白名单**：P0 模块开发严格按 docs/06 第 3 节白名单；规则数值（风险阈值、话术模板）照抄任务书，**不得自行发挥**；要动白名单外文件必须在 PR 里说明理由
3. **改表唯一合法途径是 Alembic 迁移，且必须幂等**：0001 按最新模型 create_all；**后续加列/建表先探测（查 information_schema / 表是否存在）再执行**——全新库和存量库都要能 upgrade
4. **阻塞函数禁止进入 async 路由**：`analyzer.extract_features` 是阻塞的（clone 可达数十秒），async 路由里必须 `anyio.to_thread.run_sync`（progress.py 已修，曾出事故，照抄其写法）
5. **compose 三铁律**：端口必须三段式 `hostIP:hostPort:containerPort`；顶层必须显式 `name`（中文目录名会归一化为空导致启动失败）；迁移不幂等会让全新库起不来
6. **冒烟置空 Key 用 `os.environ["DEEPSEEK_API_KEY"] = ""` 而非 pop**：config 的 .env 自动加载是 setdefault 语义，pop 后会被 `api/.env` 的真实 Key 回填，导致本地"无 Key"用例全挂（CI 无 .env 不受影响）
7. **学生可见的 5xx/降级话术不得含技术细节**（Key/HTTP 码/堆栈），细节只进 logging
8. **接口/表结构变更必须同步更新 docs/02、docs/03**；每 PR 过 docs/01 第五节审核清单

## 6. 已知坑（前人踩过，别再踩）

| 坑 | 正确做法 |
|---|---|
| 冒烟取"最新会话"偶发假红 | 用 `include_archived=False` 过滤：CI 机器快，新会话与归档会话 `updated_at` 易同秒并列致排序不稳定（曾连续 3 次 CI 假红） |
| FAQ 候选是全局沉淀（team_id=None） | 助教看板"候选待审数"为待审队列口径，不要按组过滤 |
| 本地未提交的配置改动换机器即丢 | 所有配置变更正式提交入库（config.py 的 .env 自动加载已入库） |
| 会诊/进度等功能的 LLM 依赖 | 无 Key 必须可跑通降级路径（规则层），冒烟全部无 Key 设计——降级路径也是路径 |
| 风险扫描误报未绑仓库的组 | 无快照的组跳过不算风险（docs/06 M1 明确） |
| 定时任务错过整点不执行 | APScheduler 加 `misfire_grace_time=3600`；定时函数必须幂等（同组同日不重复快照/风险） |

## 7. 代码地图

```
api/app/
  api/          auth agents sessions faq teams plans progress personas admin dashboard deps
  services/     agent_runtime router faq_matcher plan_generator llm_gateway team_import
                progress/ (analyzer.py 等)
  models/models.py   # 全部表定义；RiskRecord 已建好（risk 模块直接用，勿加列）
  alembic/versions/  # 当前链 0001 → 0002 → 0004；通知预留 0003，须接在 0004 后
  scripts/      smoke_api.py(143) smoke_progress.py(18)；新模块冒烟照此风格
web/src/
  views/        Login Chat TeamView PlanView Progress FaqView FaqAdmin PersonaAdmin
                Dashboard Manage AdminStats
  layouts/AdminLayout.vue   # 教师/助教/管理员壳；加导航改这里
  router/index.js           # 路由注册
  api/*.js                  # 接口封装层，一个模块一个文件
```

## 8. 验证体系（改完怎么证明没坏）

| 层 | 命令/方式 | 门槛 |
|---|---|---|
| 静态检查 | `ruff check api/app api/scripts` | 0 error |
| 后端冒烟 | `python api/scripts/smoke_api.py` + `smoke_progress.py` | 161 项全绿（143 + 18） |
| 新模块冒烟 | 照 `smoke_progress.py` 风格写 `smoke_risks.py` 等（≥12 项） | 全绿，进 CI |
| 前端构建 | `cd web && npm run build` | 通过 |
| 真机走查 | dev 或 compose 起服务，四角色账号各过一遍主流程 | 控制台无未捕获错误、无技术性报错文案外漏 |
| CI | PR 页面两个 check（后端/前端） | 全绿才许合并 |

## 9. 文档地图

| 文档 | 用途 | 状态 |
|---|---|---|
| docs/01 协作开发规范 | 分支/commit/PR/审核清单 | 常读 |
| docs/02 API对接规范 | 接口契约、错误格式、SSE | 接口改动必更新 |
| docs/03 数据库规约 | 迁移流程、红线、表属主地图 | 表改动必更新 |
| docs/04 环境说明 | dev/staging/prod 三环境 | 参考 |
| docs/05 代码感知任务书 | 历史任务书 | 已完成，仅参考 |
| docs/06 风险与定时任务任务书 | **P0 三件套的完整任务书**（M1/M2/M3、白名单、验收标准） | 进行中 |
| docs/07 问题清单与优先级 | v0.3.2 时期快照 | **已被 docs/13 取代**，仅历史参考 |
| docs/08 新成员对接说明 | 人类新成员 30 分钟上手 | 参考 |
| docs/09 部署手册 | Docker Compose 生产部署（含踩坑记录） | 交付物 |
| docs/10 演示脚本 | 验收/演示操作步骤 | 交付物 |
| docs/11 功能对照表 | 规划书逐条对照 | 交付物 |
| **docs/12 本文** | **Agent 交接总纲** | 起点 |
| **docs/13 剩余任务与优化规划** | **你接下来的活** | 现行规划基线 |
| docs/14 P0联调审核准备 | 规格疑点、前端边界和联调验收场景 | 待审方案，不改变 docs/06 |

## 10. 协作接口（你与 lingbojiang）

- 分工：**你** = 页面流程 / 前端 / 整合 / 仓库维护（原主负责角色）；**lingbojiang** = P0 后端三件套（docs/06，M1→M2→M3 串行，每里程碑一个 PR）
- 进度以 **Issue 状态流转**为准（Open=待做，Closed=完成），不靠口头同步
- M3 站内提醒含前端页面（RiskList.vue / NotifyCenter.vue / Chat 通知入口 / AdminLayout 导航 / router 两条路由，白名单内）：后端接口就绪后前端接入是你的主场；具体分工与超时接管预案见 docs/13 第 2 节
- 他的每个 PR 你按 docs/01 审核清单审；红灯不放行，白名单外改动要理由

---

*本文档由移交 PR 写入 main。发现文档与代码不符时：以代码为准修文档，并在你的 PR 里一并修正。*
