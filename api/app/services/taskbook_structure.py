"""只提取任务书显式周计划；不执行文档内容，不把目标指标当成已达成。"""
import re


def weekly_plan(content):
    weeks = []
    seen = set()
    for line in content.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"W\d{1,2}", cells[0], re.I) or cells[0].upper() in seen:
            continue
        seen.add(cells[0].upper())
        conditions = "；".join(f"{label}：{value}" for label, value in zip(["合格线", "良好线", "优秀线"], cells[4:7]))
        weeks.append({"name": cells[0].upper() + " · " + cells[1].split("：")[0][:80], "suggest_days": 7,
            "tasks": [
                {"title": cells[1][:200], "description": ("任务书原定工作：" + cells[1] + "；交付物：" + cells[2])[:2000],
                 "role_tag": "algorithm" if re.search(r"训练|基线|模型|学习|算法|微调|CNN", cells[1]) else "pm", "suggest_days": 4},
                {"title": f"核验{cells[0]}交付：{cells[2]}"[:200], "description": (conditions + "。以上均为验收目标，需提交实际证据后核验；不自动视为达标。")[:2000],
                 "role_tag": "test", "suggest_days": 3}]})
    return weeks[:20]
