# ZHIDAO 智导 · 课程项目指导平台

北京科技大学《人工智能原理》三人课程项目。系统把任务书、研究规划、组内协作和源码证据放进同一工作台，供学生推进课题、助教指导和教师跟进。

[本机演示复现](docs/31-队友本机复现.md) · [功能对照](docs/11-功能对照表.md) · [迭代记录](CHANGELOG.md) · [维护交接](AGENT_HANDOFF.md)

![演示样例的源码与进度页](docs/screenshots/ant-progress-desktop.png)

## 能做什么

- 组长导入任务书和维护计划，组员发起任务变更，组长审批。教师和助教在服务端权限范围内查看进度、风险并发出提醒。
- 从 ZIP 或 Git 读取源码证据，生成带时间和来源的快照。静态分析给出证据支持的估计，项目能否运行和任务是否完成还需结合实际交付核对。
- 多角色会诊分别生成专业建议，由调度角色汇总。界面流式呈现，完整轮次可回查。
- 课程演示 `5a578b9` 的测试记录共 64 项，59 通过、1 受阻、4 未执行。部署分支和本机复现后来另行迭代。长期托管及真实教学成效待验证。

## 实现与目录

```mermaid
flowchart LR
    Web["Vue 各角色工作台"] --> API["FastAPI 权限与业务接口"]
    API --> Plan["任务书、规划和审批"]
    API --> Evidence["源码分析和进度快照"]
    API --> Consult["角色会诊和调度"]
    Consult --> Model["OpenAI 兼容模型"]
    Consult -->|SSE| Web
    Plan --> DB["SQLite 或 PostgreSQL"]
    Evidence --> DB
    Consult --> DB
```

前端 Vue 3、Vite、Element Plus 位于 `web/`，API 和业务服务位于 `api/app/`，SQLAlchemy 模型迁移位于 `api/alembic/`，演示与冒烟工具位于 `api/scripts/`。生产部署配置位于根目录 Dockerfile、Compose 文件和 `deploy/`。

## 快速运行

建议 Python 3.11、Node.js 22 和 npm。Windows PowerShell，在仓库根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe -X utf8 api/scripts/serve_local_course.py ../zhidao-demo-data
```

打开 [本机登录页](http://127.0.0.1:5189/login) 或 [健康检查](http://127.0.0.1:5189/health)。首次启动用一个新数据目录，脚本会创建 SQLite 和样例数据。基础流程无需 Docker 或模型密钥。实时会诊需要另行配置本机兼容模型，其他操作系统及恢复命令见[复现指南](docs/31-队友本机复现.md)。

容器部署使用 PostgreSQL、独立的签名密钥和管理员初始密码。Compose 配置见 [.env.prod.example](.env.prod.example)，统一容器配置见 [腾讯云环境变量示例](deploy/tencent-cloud/env.example)。实际设置由部署环境注入，生产关闭快捷演示登录。

## 迭代与分工

- [#24](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/24) 交付多角色会诊。
- [#40](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/40) 集成队友贡献的 ZIP 与工期快照，处理迁移与历史数据。
- [#63](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/63) 整合课程演示和队友本机复现。
- [#65](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/65) 增加同源部署的统一容器与生产启动检查。

穆泽友担任组长，负责架构、任务分工、排期、前后端主要功能及现场主讲。GitHub 进度快照相关模块包含队友贡献，穆泽友负责将其整合到系统。详细归属以相应 PR 和团队记录为依据。
