# 智导 · 多智能体智能助教子系统

> 《人工智能原理》上机教学课题 Z-03 · 给每个课题组配一个全天候在线、八种专业视角的虚拟研发团队
> 当前版本 **v0.4.0-dev**（main 已含 PR #22–#28，收尾后打 tag v0.4.0）· 4 个角色端 · 110 项自动化冒烟全绿

## 功能全景（截至 v0.4.0-dev）

| 模块 | 能力 |
|---|---|
| 🤖 多智能体问答 | 调度者自动路由（关键词词典 → LLM 分类 → 多轮保持），8 种专业角色人设卡，SSE 流式输出，定向咨询 |
| ❓ FAQ 共性闭环 | 提问先查题库命中直答（零 LLM 消耗）→ 未命中自动沉淀候选 → 助教审核入库 → 全组复用 |
| 👥 课题组管理 | Excel 批量建组（自动建号、首登强制改密、技能标签）、成员管理 |
| 📋 任务书与规划 | 组长录入任务书（多版本可回看）→ AI 生成研究规划（里程碑/任务/建议角色/周期）→ 看板任务管理 |
| 📈 进度感知 | Git 仓库绑定（组内共享）、近 7 天特征提取、规则+LLM 融合进度判定、快照历史与趋势 |
| 👨‍🏫 教师端 | 全局进度看板（红黄绿）、FAQ 热点统计、Excel 建组 |
| 🧑‍🏫 助教端 | 所带组跟进、FAQ 候选审核与维护、人设卡管理 + 试问调试、建组 |
| 💬 会诊模式 | 勾选多个角色分段作答 + 调度者汇总，历史会话完整还原 |
| 🔍 会话检索 | 历史会话按标题 / 消息内容关键词检索（限本组） |
| 📊 用量统计 | 管理员查看 LLM 调用用量统计（管理员端首块） |

开发中：风险预警（滞后/失活/测试缺失）、每日定时快照、站内提醒（P0 三件套，Issues #10/#19/#16）→ 接手与规划见 **docs/12 / docs/13**。

## 快速启动

```bash
# 1. 配置密钥（Key 不进 Git）
copy .env.example .env        # 填入 DEEPSEEK_API_KEY

# 2. 一键启动（api 容器自动执行数据库迁移 + 种子数据）
docker compose up -d --build

# 3. 访问
#    前端     http://localhost:8080
#    API 文档 http://localhost:8000/docs
```

本地开发（免 Docker / 免 PostgreSQL，详见 [docs/04-环境说明](docs/04-环境说明.md)）：

```bash
cd api && pip install -r requirements.txt
set DATABASE_URL=sqlite:///./dev_data/dev.db
alembic upgrade head && python -m app.seeds.seed
uvicorn app.main:app --reload --port 8000

cd web && npm install && npm run dev   # http://localhost:5173
```

## 演示账号

| 账号 | 密码 | 角色 |
|---|---|---|
| stu101 | Stu@1234 | 学生（第1组组长） |
| ta001 | Ta@123456 | 助教（带 G01/G02） |
| teacher001 | Teacher@123 | 教师 |

> 学生首登强制改密；管理员 admin / Admin@123456 首登强制改密。

## 技术架构（一句话）

前端 Vue3 + Element Plus；后端 FastAPI + SQLAlchemy + Alembic + PostgreSQL（开发可用 SQLite）；LLM 走 DeepSeek（OpenAI 兼容，密钥仅经环境变量注入）；问答链路为「FAQ 题库比对 → 调度者路由（L1 词典/L3 LLM/多轮保持）→ 角色人设卡 + 流式生成 → 落库与沉淀」。

## 团队协作（新成员从这里开始）

1. 读 [docs/08-新成员对接说明.md](docs/08-新成员对接说明.md)（clone/环境/工作流，10 分钟上手）
2. 读 [docs/01-协作开发规范.md](docs/01-协作开发规范.md)（分支/commit/PR 规则）
3. 到 **Issues** 领任务：每个任务有编号、验收标准、负责人；进度以 Issue 状态为准（Open=待做，Closed=完成）

> **AI Agent 接手本项目**：直接读 [docs/12-Agent交接总纲](docs/12-Agent交接总纲.md) → [docs/13-剩余任务与优化规划](docs/13-剩余任务与优化规划.md)，无需任何历史上下文即可开工。

## 文档导航

| 文档 | 内容 |
|---|---|
| [docs/01-协作开发规范](docs/01-协作开发规范.md) | 分支模型、commit/PR 规则、审核清单、版本回溯 |
| [docs/02-API对接规范](docs/02-API对接规范.md) | 接口契约、错误格式、SSE 事件、新增接口步骤 |
| [docs/03-数据库规约](docs/03-数据库规约.md) | 迁移流程、红线、表属主地图 |
| [docs/04-环境说明](docs/04-环境说明.md) | dev / staging / prod 三环境跑法 |
| [docs/05-代码感知任务书](docs/05-代码感知模块任务书.md) | 已完成（历史参考） |
| [docs/06-风险与定时任务任务书](docs/06-风险与定时任务任务书.md) | **进行中**（lingbojiang） |
| [docs/07-问题清单与优先级](docs/07-问题清单与优先级.md) | v0.3.2 时期问题快照（已被 docs/13 取代） |
| [docs/08-新成员对接说明](docs/08-新成员对接说明.md) | 新成员 30 分钟上手 |
| [docs/09-部署手册](docs/09-部署手册.md) / [docs/10-演示脚本](docs/10-演示脚本.md) / [docs/11-功能对照表](docs/11-功能对照表.md) | 交付三件套（部署/演示/对照） |
| [docs/12-Agent交接总纲](docs/12-Agent交接总纲.md) | **AI Agent 无上下文接手入口** |
| [docs/13-剩余任务与优化规划](docs/13-剩余任务与优化规划.md) | **现行规划基线**（剩余任务/优先级/收尾清单） |

CI：每个 PR 自动跑后端 lint + 110 项冒烟 + 前端构建，绿了才允许合并。
