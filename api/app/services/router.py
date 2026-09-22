"""调度者路由：L1 关键词词典 → L3 LLM 分类 → 多轮保持 → 兜底。

L2 语义层（embedding）按方案 W3 再上，此处预留接口位。
"""
import json
import re

from app.services.llm_gateway import LLMError, chat_once

# 8 个业务角色（dispatcher 为调度者本身，不承接直答）
ROLE_DESCRIPTIONS: dict[str, str] = {
    "pm": "产品经理：需求分析、功能设计、用户故事、产品价值、原型设计",
    "project_manager": "项目经理：排期计划、任务分工、里程碑、进度风险、团队协作",
    "frontend": "前端开发：Vue/React、页面组件、CSS 样式、浏览器兼容、前端工程化",
    "backend": "后端开发：接口设计、数据库、服务端逻辑、鉴权、缓存、性能",
    "algorithm": "算法设计：模型选型、训练调参、数据集、特征工程、评估指标、机器学习/深度学习",
    "test": "测试：测试用例、单元测试、自动化测试、覆盖率、Bug 分析、质量保障",
    "ui": "UI 设计：界面布局、配色、设计规范、交互体验、图标与视觉",
    "deploy": "部署运维：Docker、Nginx、服务器、CI/CD、域名、上线与环境配置",
}

L1_KEYWORDS: dict[str, list[str]] = {
    "frontend": [
        "前端", "vue", "react", "组件", "页面", "css", "样式", "布局", "javascript", "js",
        "typescript", "ts", "浏览器", "响应式", "vite", "webpack", "路由跳转", "跨域",
    ],
    "backend": [
        "后端", "接口", "api", "数据库", "sql", "索引", "事务", "redis", "缓存", "鉴权",
        "jwt", "中间件", "fastapi", "django", "spring", "orm", "建表", "字段", "并发", "消息队列",
    ],
    "algorithm": [
        "算法", "模型", "训练", "数据集", "特征", "准确率", "评估", "机器学习", "深度学习",
        "embedding", "向量", "聚类", "分类器", "回归", "调参", "过拟合", "神经网络", "llm", "提示词工程",
    ],
    "test": [
        "测试", "单测", "单元测试", "用例", "覆盖率", "pytest", "junit", "回归测试", "自动化测试",
        "压测", "bug", "缺陷", "冒烟",
    ],
    "ui": [
        "ui", "界面", "设计稿", "配色", "原型", "交互", "字体", "图标", "用户体验", "figma",
        "视觉", "切图",
    ],
    "deploy": [
        "部署", "docker", "compose", "k8s", "kubernetes", "nginx", "服务器", "上线", "ci", "cd",
        "打包", "环境配置", "域名", "https", "证书", "运维", "发布",
    ],
    "pm": [
        "需求", "产品", "用户故事", "prd", "功能设计", "竞品", "用户痛点", "价值", "场景", "mvp",
    ],
    "project_manager": [
        "排期", "进度", "里程碑", "分工", "协作", "计划", "延期", "任务分配", "风险管理", "周报",
        "节点",
    ],
}

_FALLBACK_ROLE = "backend"

_L3_SYSTEM = (
    "你是多智能体系统的调度者，负责把用户问题路由给最合适的角色。"
    "候选角色及职责如下：\n"
    + "\n".join(f"- {code}: {desc}" for code, desc in ROLE_DESCRIPTIONS.items())
    + '\n\n只输出一个 JSON 对象：{"role_code": "<角色代码>"}，不要输出任何其他内容。'
)


def _l1_scores(text: str) -> dict[str, int]:
    t = text.lower()
    scores: dict[str, int] = {}
    for role, words in L1_KEYWORDS.items():
        s = 0
        for w in words:
            if w in t:
                s += len(w)  # 越长的关键词权重越高
        scores[role] = s
    return scores


def l1_route(text: str) -> str | None:
    """唯一最高分命中才路由；并列/零分返回 None 交给下一层。"""
    scores = _l1_scores(text)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_role, top_score = ranked[0]
    second_score = ranked[1][1]
    if top_score > 0 and top_score > second_score:
        return top_role
    return None


async def l3_route(question: str) -> str | None:
    """LLM 分类，返回合法 role_code 或 None。"""
    try:
        text, _ = await chat_once(
            messages=[
                {"role": "system", "content": _L3_SYSTEM},
                {"role": "user", "content": question[:1500]},
            ],
            temperature=0.0,
            max_tokens=30,
        )
    except LLMError:
        return None
    m = re.search(r'"role_code"\s*:\s*"([a-z_]+)"', text)
    if not m:
        m = re.search(r"\b([a-z_]+)\b", text)
    if not m:
        return None
    code = m.group(1)
    try:
        code = json.loads(text).get("role_code", code) if text.strip().startswith("{") else code
    except json.JSONDecodeError:
        pass
    return code if code in ROLE_DESCRIPTIONS else None


async def route_question(
    question: str, forced_role: str | None = None, last_role: str | None = None
) -> tuple[str, str]:
    """返回 (role_code, route_source)。多轮保持：短追问直接沿用上一角色。"""
    if forced_role and forced_role in ROLE_DESCRIPTIONS:
        return forced_role, "forced"

    l1 = l1_route(question)
    if l1:
        return l1, "l1"

    if last_role and len(question.strip()) <= 6:
        return last_role, "keep"

    l3 = await l3_route(question)
    if l3:
        return l3, "l3"

    if last_role:
        return last_role, "keep"
    return _FALLBACK_ROLE, "fallback"
