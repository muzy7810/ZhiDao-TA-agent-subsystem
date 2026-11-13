# 02 · API 对接规范（前后端共同契约）

> 任何接口变更 = 改代码 + 改本文档，同一 PR 内提交。
> 自动文档：后端启动后访问 `http://localhost:8000/docs`（Swagger，可直接调试）。

---

## 一、基础约定

| 项 | 约定 |
|---|---|
| 基础路径 | `/api/v1/...`（`settings.API_V1_PREFIX`） |
| 数据格式 | 请求/响应均为 JSON（`Content-Type: application/json`），流式接口除外（SSE） |
| 认证 | 登录换 JWT → 后续请求带 `Authorization: Bearer <token>`；token 有效期 12h |
| 时间 | 响应中一律 ISO 8601 字符串（`2026-09-22T10:00:00`） |
| ID | 一律整数（BIGINT），字符串形式的 id 无效 |

## 二、HTTP 状态码与错误格式

| 状态码 | 含义 | 前端处理 |
|---|---|---|
| 200 | 成功 | 正常消费 |
| 400 | 参数错误/业务校验失败 | `ElMessage.error(detail)` |
| 401 | 未登录/token 失效 | 清 token → 跳 `/login`（axios 拦截器已实现） |
| 403 | 已登录但无权限/账号停用 | 提示，不跳转 |
| 404 | 资源不存在（含跨组越权访问，一律 404 防探测） | 提示 |
| 500 | 服务器异常 | 提示"服务异常" |

错误响应统一 FastAPI 默认格式：

```json
{ "detail": "人话描述，可直接展示给用户" }
```

**约定**：`detail` 必须是可直接展示的中文（不是堆栈、不是英文字段名）。面向学生的 5xx/降级话术不得含技术细节（Key 名、HTTP 状态码、堆栈、响应体），技术细节一律写后端日志（`logging`），学生可见话术统一走「AI 助教暂时休息/服务暂时不可用，请联系助教」类人话。

## 三、新增接口的标准步骤（后端）

```text
1. schema    app/schemas/<模块>.py     —— Pydantic 入参/出参模型
2. router    app/api/<模块>.py         —— APIRouter(prefix="/<资源>", tags=["<模块>"])
3. 注册      app/main.py               —— app.include_router(..., prefix=settings.API_V1_PREFIX)（一行）
4. 权限      app/api/deps.py           —— 复用 get_current_user / require_roles("teacher","ta")
5. 验证      /docs 手测 + smoke_api.py 补用例
6. 文档      本文件「接口清单」补一行
```

命名：资源用**复数名词**（/sessions、/personas）；动作放子路径（`POST /progress/{team_id}/refresh`）；过滤参数用 query（`?include_archived=true`）。

## 四、SSE 流式接口契约（对话类接口专用）

请求仍是 `POST + JSON`，响应为 `text/event-stream`，事件格式：

```text
event: meta
data: {"session_id": 1, "route": {"role_code": "deploy", "role_name": "部署工程师", "source": "l1"}}

event: delta
data: {"content": "增量文本…"}

event: done
data: {"session_id": 1, "role_code": "deploy", "tokens_in": 120, "tokens_out": 300}

event: error
data: {"message": "人话错误描述"}
```

会诊模式（`consult_roles` ≥2 个角色时）在 meta 与 delta 之间插入分段事件：

```text
event: segment
data: {"role_code": "test", "role_name": "测试工程师", "index": 1, "total": 3}
```

- 事件顺序：`meta` →（会诊：N+1×(`segment` → N×`delta`)，末段带 `"summary": true`，由调度者汇总）→ `done` 或 `error`；前端每收到 `segment` 新建一个气泡，后续 `delta` 归属当前段
- `route.source` 枚举：`forced`（定向）/ `l1`（关键词路由）/ `l3`（LLM 路由）/ `keep`（多轮延续）/ `fallback`（兜底）/ `faq`（FAQ 标准答案直出，role_code='faq'，不调用 LLM）/ `consult`（多角色会诊，role_code='consult'）
- 前端解析器已实现：`web/src/api/chat.js` 的 `streamChat(body, handlers)`（会诊段走 `handlers.onSegment`）
- **新增流式接口必须复用** `app/services/agent_runtime.py` 的 `sse_event()`，不要手拼字符串

## 五、当前接口清单（V0.1 已实现）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | /api/v1/auth/login | 公开 | 登录，返回 token + must_change_password |
| POST | /api/v1/auth/change-password | 登录 | 改密（首登强制），撤销全部旧凭证并返回替换token |
| GET | /api/v1/teams/my | 登录 | 学生→本组；助教→所带组；教师→全部 |
| GET | /api/v1/personas | 登录 | 9 张人设卡公开信息（不含 prompt 正文） |
| GET | /api/v1/personas/manage | ta/teacher | 人设卡管理列表（含 system_prompt、版本号与版本历史） |
| PUT | /api/v1/personas/manage/{role_code} | ta/teacher | 保存产生新版本（历史链完整：补记旧版快照 + 记录新版） |
| POST | /api/v1/personas/manage/{role_code}/test | ta/teacher | 试问调试：即时返回回答，不落库；body.system_prompt 可传草稿即时验证 |
| GET | /api/v1/faq?keyword=&tag= | 登录 | FAQ 检索（confirmed，频次降序） |
| GET | /api/v1/faq/stats | teacher/admin 全局热点；ta 跟进指标 | 教师/管理员：排行 + 标签分布 + total；助教：候选待审数 + 今日入库数（scope 字段区分） |
| GET | /api/v1/faq/candidates | ta/teacher | 候选审核队列 |
| POST | /api/v1/faq | ta/teacher | 手动创建 confirmed FAQ |
| POST | /api/v1/faq/{id}/confirm | ta/teacher | 候选编辑后入库 |
| PATCH | /api/v1/faq/{id} | ta/teacher | 编辑 / 停用 / 启用 |
| GET | /api/v1/dashboard/teams | teacher/admin 全量、ta 所带 | 组进度红黄绿汇总 |
| GET | /api/v1/admin/stats | admin | 管理员统计：LLM 调用/Token 按日聚合（近 14 天）+ 累计、14 张表存储概况、用户规模（口径：agent 消息且非 FAQ 直答记 1 次调用） |
| POST | /api/v1/agent/chat | 学生 | 对话三模式：自动路由 / 定向 role_code / 会诊 consult_roles（2-4 个启用角色，dispatcher 自动剔除并负责汇总），SSE |
| GET | /api/v1/sessions | 学生 | 本组会话列表 ?include_archived= ；?keyword= 按标题或消息内容检索（仅本组范围） |
| PATCH | /api/v1/sessions/{id} | 学生 | 归档/恢复 {status} |
| GET | /api/v1/sessions/{id}/messages | 学生 | 会话历史（组内共享） |
| GET | /health | 公开 | 健康检查 |

**已实现**（V0.2，代码感知模块，契约见 docs/05 任务书）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/v1/progress/{team_id}/repo | 绑定 Git 仓库（组内共享） |
| POST | /api/v1/progress/{team_id}/refresh | 手动刷新，生成快照（规则+LLM 融合，无 Key 降级） |
| GET | /api/v1/progress/{team_id}?limit=30 | 当前 + 历史快照列表 |

另有任务书与规划接口（V0.2 第二批）：POST/GET /api/v1/taskbooks、GET /api/v1/plan、POST /api/v1/plan/generate、POST/PATCH/DELETE /api/v1/plan/tasks[/{id}]、PATCH /api/v1/teams/my/skills。其中 GET /api/v1/taskbooks 分角色：学生（含组长）返回本组全部版本；教师/管理员传 `?team_id=` 只读查看指定组全部版本（缺参 400，组不存在 404）；助教 403。

## 六、前端对接约定

- 所有请求走 `web/src/api/index.js` 的 `http` 实例（拦截器统一处理 token/401）
- 新模块建 `web/src/api/<模块>.js`，不在组件里裸写 axios
- SSE 用 `streamChat`，不要用 EventSource（它不支持 POST 与 Authorization 头）
- 渲染 AI 回答必须走 `Chat.vue` 里同一个 `render()`（markdown-it，`html:false` 防 XSS）


## 2026-10-23 核心流程补齐（功能分支，合入状态以 PR 为准）

以下路径均在 `/api/v1` 下，全部要求登录。新建或重置密码后的账号只能调用 `/auth/change-password`，业务接口返回 403；重置、角色变更和停启用会使旧 JWT 失效（`ver` 校验）。

| 方法与路径 | 权限 | 入参 / 响应 |
|---|---|---|
| GET /admin/users | admin | q、role、page、size；返回 total/items，不含密码哈希 |
| POST /admin/users | admin | username、real_name、role、password；首次登录改密 |
| PATCH /admin/users/{id} | admin | real_name/role/status；禁止停用或降权自己，保留有效管理员；有关联组时须先调整关系再改角色 |
| POST /admin/users/{id}/reset-password | admin | password；本人使用个人改密接口；不记录明文密码 |
| GET /admin/logs | admin | page，每页 20 条操作记录 |
| POST /teams/import、GET /teams/import-template | teacher/ta/admin | 原 Excel 契约不变，管理员可导入学生账号和课题组；工作人员账号由专用账号页创建 |
| POST /plan/tasks、DELETE /plan/tasks/{id} | 本组学生 | 组长直接生效；组员返回 `{pending:true,request_id}`，任务不变，不能按原成功响应直接刷新为已完成 |
| GET /plan/requests | 本组学生 | 组长看本组，成员只看本人，最近 200 条，包含申请内容、状态和理由 |
| POST /plan/requests/{id}/review | 本组组长 | decision=approved/rejected、reason；不能自审；重复提交已审核结果不重复执行 |
| POST /plan/tasks/bulk | 本组学生 | task_ids(1–100)、action=edit/delete、patch；同一版本内执行，先校验所有目标再写入；只修改显式字段，日期/角色 null 可清空，其他必填字段不可清空 |
| POST /taskbooks/import | 本组组长 | multipart file；PDF/DOCX/MD/TXT，最大 10MB，PDF ≤100页、DOCX 解压 ≤30MB、正文 ≤20000字符；仅返回预览文字，确认后复用 POST /taskbooks 保存新版本 |
| POST /agent/dispatch | 本组学生 | 沿用 ChatIn；返回 roles/mismatch/reason，手动选择前置提醒。会话归属和归档状态均验证 |

当前规划的任务条目含 `revision`。Web 对单项 PATCH/DELETE 发送 `X-Task-Revision`，对批量操作发送与全部 task_ids 一一对应的 `revisions` 对象。服务端锁定课题组后比对；任何一项过期返回 409，整批不写入。调用方应保留输入、重新读取并核对；旧调用方可省略该字段，但不享有这一保护。

审批通过前会复核申请人仍在本组、创建所基于的规划版本未变化、待删除任务仍与申请快照相同。冲突返回 409，状态和所有任务均回滚，组长可驳回后让成员重新申请；跨组 id 返回 404。

SSE 新增 `notice` 事件，形如 `{"roles":["backend","frontend"],"mismatch":false,"reason":"…"}`。自动每轮判断，单领域走单角色（route.source=auto）；跨领域 2–4 个角色复用 consult 分段、调度者汇总及逐段历史。手动选择仍有最终决定权，错配提醒允许保留或使用推荐；FAQ 单角色命中仍直接返回、不调用分类器。没有可用角色时清晰报错，分类失败按上轮启用角色/后端/其他启用角色降级。

文件导入不保存原文件、不是 OCR；扫描 PDF、加密/损坏文件、旧 DOC、超长内容均明确报错，不截断或自动生成版本。界面先展示任务书正文，再展开编辑。

## 2026-10-23 源码与项目基线集成

- `POST /progress/{team_id}/archives`：本组学生上传ZIP（50MB），返回201及id、filename、sha256、source_files、total_source_lines、net_lines_delta、uploaded_at。与最新版本SHA256相同则返回原记录并增加 `reused: true`，不增加版本、不刷新上传时间；可修复同版本留存文件。
- `PUT /progress/{team_id}/schedule`：仅组长，`{start_date: YYYY-MM-DD, total_days: 1..3650整数}`；工期不能改写旧快照。
- `POST /taskbooks/upload`：组长multipart文件、title、start_date、total_days，原子创建项目书新版本与工期，返回来源哈希，原文件不保留。
- `POST /progress/{team_id}/refresh`：使用最新ZIP、任务书和规划生成快照；无ZIP400；模型不可用返回200规则快照及warning。
- `GET /progress/{team_id}`：增加archive、schedule、is_leader；快照增加trigger，metrics含rule、model、evidence、next_steps、assessment_mode。旧快照兼容。
- `GET /progress/{team_id}/model`、`POST /progress/{team_id}/model/test`：本组模型状态和固定文字连通测试，不传项目资料。
- 旧`POST /progress/{team_id}/repo`保留迁移提示，返回400；ZIP上传次数不计作Git提交数。
- 非学生修改403，跨组404，超大ZIP413；损坏文件400。规则估计不等于功能验收。


## 2026-10-23 职责契约更新

以docs/17为当前权限基线：`GET /dashboard/teams`及`GET /dashboard/teams/{team_id}`限教师（全组）与助教（所带组）；详情只读任务书、规划及最近30份快照，不含会话正文和源码存储位置。教师独占教学编组列表、模板及导入；管理员不得访问教学过程资料。

FAQ统计面向教师/助教，候选审核/入库维护仅助教，候选范围为全局及所带组。人设管理/试问仅助教，公开角色简介保持原契约。

管理员`GET /admin/users/import-template`下载账号模板；`POST /admin/users/import`接收2MB内xlsx，最多500行，列为账号/姓名/角色/初始密码，整批验证且只创建新账号，不修改编组。错误400、并发冲突409。`GET /admin/logs`增加action与user_id过滤。模型配置摘要与固定连通探测迁至`GET /admin/model`、`POST /admin/model/test`，学生不再操作模型配置探测。


2026-10-24新增教学风险API：GET /risks、POST /risks/scan、PATCH /risks/{id}，职责、过滤和规则见docs/18。

GET /admin/scheduler（仅管理员）：enabled/running/timezone/hour/next_run_at/last_run，返回调度实际状态与最近汇总，不含教学正文或配置密钥。


## 2026-10-24 提醒与任务书生成

通知API：POST /teams/{team_id}/notify（teacher/ta，跨组404）、GET /notifications（student本人或teacher/ta指导范围）、GET /notifications/unread-count（student）、PATCH /notifications/{id}/read（student本人）。发送title1–200、content1–5000字符，request_key可选UUID；返回{id,recipients}，重试同内容幂等，冲突409，空组400。个人已读原子更新，不影响其他学生；分页参数非法422。

POST /plan/generate新增mode=ai|auto|taskbook，默认ai保持旧契约；网页使用auto，无可用模型但存在显式周计划时返回200并标明generated_by=taskbook、generation_note。返回来源不可混称AI生成。完整职责、取证上限、验收事实见docs/18。

## 2026-10-25 对抗审查契约增补

- `POST /auth/change-password` 成功返回 `{ok:true, access_token, token_type:"bearer", must_change_password:false}`。客户端立即替换旧token；所有其他旧会话下次请求返回401。JWT必须包含sub/exp/iat/ver，非法身份、类型或版本返回401。
- `POST /teams/import` 仍仅教师开放；上方历史表格中的teacher/ta/admin描述已被docs/17替代。xlsx最多2MB、1000行成员、32列，展开最多20MB/2000条目；拒绝公式及超长字段；表头可调序。超过原文件大小返回413，其他解析问题沿用原导入错误明细。
- 进度刷新会验证留存ZIP哈希，丢失或损坏返回400并提示重新上传。派生特征升级不改旧快照。`source_files`保留非空可解码源码数量口径；服务端留存特征的`analyzable_source_files`控制参与结构计分的文件数；响应通过rule.checks和diagnostics解释排除的语法异常或占位声明。详见docs/19。

## 2026-10-30 进度双轨契约增补

- `POST /progress/{team_id}/repo` 恢复为真实绑定/解绑接口（PR #51）：仅接受白名单协议（https 或 file），空字符串解绑，克隆命令以 `--` 防止参数注入。上文2026-10-23集成段中“旧接口仅返回迁移提示”的描述已被本节替代。
- `POST /progress/{team_id}/refresh` 新增可选 JSON 体 `{source: "git"|"zip"}`，缺省 `zip`；`source=git` 时浅克隆绑定仓库，生成 `metrics.source=git`、`algorithm_version=git-evidence-v1` 的同构结构证据与融合评估快照，`evidence.recent_commits` 留痕最近提交，`limitations` 声明未核验提交者身份。私有仓库暂不支持。Git 轨的部署文件名与源码后缀按小写判断，与 ZIP 轨同构（2026-10-30 修复）。
- `GET /progress/{team_id}` 回显 `repo_url`。
- 模型状态与固定连通探测不在 `/progress` 下：实际接口为 `GET /admin/model`、`POST /admin/model/test`（仅管理员）；2026-10-23集成段中的 `/progress/{team_id}/model` 路径已不存在。
- 进度评估模型输出兼容：`next_steps` 接受字符串数组或对象数组（对象按字段值拼接），超过6条截断；模型调用失败与返回内容校验失败分别返回不同 warning，均回退规则层并标记 `assessment_mode=rule_fallback`。

## 2026-11-12 受控试运行审计：对话、FAQ、源码与规划契约

- 对话：`meta.session_id` 对新会话可为空；最终以 `done.session_id` 为准。只有收到 `done` 才表示问题与所有回答已提交同一事务。模型超时、错误、空回复、上游缺 `[DONE]` 或生成截断只发 `error`，未完成轮次不写历史；已展示的增量仅为预览。无终态的客户端断线不能判定已提交与否，重试前查会话历史。
- 自动模式默认单专业角色；多角色会诊只在用户明确选 ≥2 个启用角色时启动，最后汇总。显式单角色不再先跑模型建议；审核过的 FAQ 仍优先返回，命中零模型调用。`POST /agent/dispatch` 仍可用于独立建议，`notice` 不再是对话必发事件。
- 聊天原文自动生成的 FAQ 候选仅所带组助教可见、组内计频。旧无组归属原文候选不对外查询或发布，数据保留；手建及经明确编辑确认的标准问答仍全局共享。
- `POST /progress/{id}/repo` 只接受公开 `https://github.com/账号/仓库`，空字符串解绑。刷新复验旧地址；文件、本机、其他站点和重定向不受支持，其他来源请用 ZIP。
- 规划原文提取除 W1/W2 表格外，支持 Markdown “第1周 / W1”标题及其显式列表。提取项仍是待办和目标；不据勾选文字认定完成。

## 2026-11-13 第二轮用户流程契约

- `POST /agent/chat` 接受可选 `request_key`（UUID v4）。同一学生、同一组使用同一键重试完全相同的 `session_id/message/role_code/consult_roles`，如已提交则只发送 `done`（`{session_id, replayed:true}`），客户端用会话历史恢复显示；不新建会话、不重复保存消息、不再调用模型。键与请求内容冲突返回 409；同进程相同键尚在处理时返回 SSE `error`，稍后用原键恢复；未提交的中断轮次可用原键重新生成。重试历史读取仍经本组会话权限检查。省略键时保留旧客户端契约。页面离开后不在本机保存问题和重试内容，仍可用已保存会话历史。
- 对话模型只接收本组项目名称、匿名角色技能、任务书/规划存在与对应状态及组内任务状态计数作为背景，任务书和任务正文不主动加入背景；组内状态不作为功能验收证据。
- `GET /dashboard/teams` 另返回 `open_risk_count`（待处理风险数）及 `high_risk_count`（其中高风险数），受原有角色/组范围限制；这两个字段与静态 `progress_pct` 是独立含义。`GET /risks` 先按风险级别、同级按最新在前。
- `GET /notifications` 支持正整数 `notification_id` 精确过滤，仍须通过原有列表权限。教师/助教可读授权范围的 `team_no/team_name` 和固定收件记录汇总 `recipients/read_count`（无个人阅读名单）；学生只读自己的收件记录，`current_team` 表示当前组，原组历史仅保留已收正文和来源，不回显该组当前名称，也不提供前往原组的操作。

## 2026-11-13 第三轮独立复验后契约

- `GET /agent/chat/receipts/{request_key}`：只读查询当前学生、当前组已提交回执，返回 `{session_id}`；未提交、同组他人或其他组一律 404，不触发模型调用。正文仍用原会话接口按组读取。浏览器仅在同标签页会话存储中留最近未确认的 UUID，不保存未提交的提问正文。
- `POST /progress/{team_id}/refresh` 可选 `request_key`（UUID）；按组和发起者复用原快照，即便有更新的快照；同键换 ZIP/Git 返回 409，并发繁忙可用同键重试。`GET /progress/{team_id}?request_key=…` 返回当前账号的 `requested_snapshot` 或 null，与本组最新 `current` 独立。
- 旧规划的直接编辑、删除、批量及未处理删除申请的通过返回 409；申请仍可驳回、当前规划仍可正常写。用同组旧任务书新建规划返回 409，跨组或不存在的资源仍 404。
- `assessment_mode=rule_fallback` 的快照可保留原规则值和源码结构依据；新结果不计算工期偏差，`GET /dashboard/teams` 返回 `health=review`、`progress_pct=null`，扫描不会据此新建低进度高风险。测试结构、源码活动是独立线索。同一已处置的测试结构证据不因重复扫描或同一归档重评而重开；新证据仍可出现。旧风险与快照不回写。

## 2026-11-13 RC 登录入口与隔离内测

- `GET /auth/entry-options`：公开只读接口。始终返回管理员统一开通账号的说明和可选 `account_access.request_url`；只有 `APP_ENV=test` 且后端显式设置 `DEMO_LOGIN_ENABLED=true` 时才返回五个固定演示角色。响应不含密码、JWT 或数据库位置。
- `POST /auth/demo-login`：请求体 `{role_key}`，只接受 `admin|teacher|ta|student_leader|student_member`。后端同时校验演示开关、测试环境、本机回环来源、账号状态/角色及学生组长身份；返回普通 `LoginOut`。任一条件不满足时不开放或拒绝，生产配置中出现演示开关会阻止启动。
- 演示角色固定映射为 `admin`、`teacher001`、`ta001`、`stu201`（G02 组长）和 `stu202`（G02 组员）；前端只展示角色、用户名和权限建议，不持有测试口令。`serve_rc_demo.py` 在只读复制的数据库副本上统一生成随机口令并关闭首登改密；原库不变。
- 普通环境不开放匿名注册。登录页的 `entry-options.account_access` 必须解释由课程管理员开通；`ACCOUNT_REQUEST_URL` 仅接受 `https://`、`http://` 或 `mailto:`，用于可选的课程申请入口。
- 生产环境 `DEMO_LOGIN_ENABLED` 必须为 false；前端不能仅靠隐藏按钮保护演示登录。新的生产配置回归会把 true 视为启动错误。
