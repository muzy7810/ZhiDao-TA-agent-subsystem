"""只提取任务书显式周计划；不执行文档内容，不把目标指标当成已达成。"""
import re

_WEEK_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(?:第\s*(\d{1,2})\s*周|W(\d{1,2}))"
                           r"(?:\s*[：:·\-]\s*(.{1,80}))?\s*#*\s*$", re.I)
_BULLET = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,2}[.、)])\s+(.+?)\s*$")
_OTHER_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_FENCE = re.compile(r"^\s{0,3}(\x60{3,}|~{3,})")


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
    if weeks:
        return weeks[:20]

    # 普通 Markdown 周计划也能在模型不可用时提取。只取显式周标题下的列表，
    # 不从其它章节或代码块猜测任务。
    current = None
    fence = None
    for line in content.splitlines():
        marker = _FENCE.match(line)
        if marker:
            delim = marker[1]
            if not fence:
                fence = delim
            elif delim[0] == fence[0] and len(delim) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        heading = _WEEK_HEADING.match(line)
        if heading:
            number = int(heading[1] or heading[2])
            name = f"W{number}"
            if not 1 <= number <= 99 or name in seen or len(weeks) >= 20:
                current = None
                continue
            seen.add(name)
            current = {"name": name + (" · " + heading[3].strip() if heading[3] else ""),
                       "suggest_days": 7, "tasks": []}
            weeks.append(current)
            continue
        if _OTHER_HEADING.match(line):
            current = None
        bullet = _BULLET.match(line)
        if not current or not bullet or len(current["tasks"]) >= 20:
            continue
        title = re.sub(r"^\[[ xX]\]\s+", "", bullet[1]).strip()
        if not title:
            continue
        current["tasks"].append({"title": title[:200], "description": "来自任务书的计划项；待实际核验。",
                                 "role_tag": "pm", "suggest_days": 1})
    return [week for week in weeks if week["tasks"]]
