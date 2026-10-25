"""课题组 Excel 导入解析服务。

模板列固定：组号 | 组名 | 学号 | 姓名 | 是否组长 | 助教工号（每行一个成员，同组成员多行）。
返回三段：通过校验的组列表 / 错误明细（行级+组级）/ 警告（不阻断）。
"""
import io
import zipfile
from itertools import islice

from openpyxl import load_workbook

REQUIRED_COLUMNS = ["组号", "组名", "学号", "姓名", "是否组长", "助教工号"]
_LEADER_TRUE = {"是", "y", "yes", "true", "1", "组长"}
MAX_BYTES = 2 * 1024 * 1024


def cell_str(value) -> str:
    """单元格归一化为字符串；openpyxl 会把纯数字读成 int/float，防学号变 '230101.0'。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _is_leader(value) -> bool:
    return cell_str(value).lower() in _LEADER_TRUE


def _err(team_no: str, row: int, reason: str) -> dict:
    return {"team_no": team_no, "row": row, "reason": reason}


def parse_workbook(data: bytes) -> tuple[list[dict], list[dict], list[str], list[str]]:
    """解析导入文件。返回 (valid_groups, errors, warnings, skipped_team_nos)。

    valid_groups 元素：{team_no, name, ta_username, members:[{username, real_name, is_leader}], rows}
    skipped_team_nos：解析阶段即失败（组名/组长/助教列不合规）而未进入落库的组号。
    """
    if not data or len(data) > MAX_BYTES:
        return [], [_err('', 0, '课题组表格不能为空，且不能超过2 MB')], [], []
    wb = None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(e.file_size for e in entries) > 20 * 1024 * 1024:
                return [], [_err('', 0, '表格展开内容过大，请拆分导入')], [], []
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        ws = wb.worksheets[0]
        if (ws.max_column or 0) > 32 or (ws.max_row or 0) > 1001:
            return [], [_err('', 0, '表格最多1000行成员、32列，请清除多余格式后重试')], [], []
        # Never materialise an unbounded sheet, including forged dimensions.
        rows = [list(r) for r in islice(ws.iter_rows(max_col=32, values_only=True), 1002)]
        if len(rows) > 1001:
            return [], [_err('', 0, '表格最多1000行成员')], [], []
        if any(isinstance(value, str) and value.startswith('=') for row in rows for value in row):
            return [], [_err('', 0, '请将公式转换为文本后导入')], [], []
    except Exception:
        return [], [_err("", 0, "无法解析 Excel 文件，请下载并使用系统提供的模板")], [], []
    finally:
        if wb:
            wb.close()

    if not rows or not any(cell_str(c) for c in rows[0]):
        return [], [_err("", 0, "文件内容为空")], [], []

    header = [cell_str(c) for c in rows[0]]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        return [], [_err("", 1, f"表头缺少必需列：{'、'.join(missing)}，请使用系统模板")], [], []
    idx = {name: header.index(name) for name in REQUIRED_COLUMNS}

    data_rows = rows[1:]
    if not any(any(cell_str(c) for c in r) for r in data_rows):
        return [], [_err("", 0, "模板没有数据行")], [], []

    groups: dict[str, dict] = {}
    errors: list[dict] = []
    warnings: list[str] = []
    seen_student: dict[str, str] = {}  # 学号 -> 首次出现的组号

    for rowno, row in enumerate(data_rows, start=2):
        values = {name: cell_str(row[idx[name]]) if idx[name] < len(row) else "" for name in REQUIRED_COLUMNS}
        if not any(values.values()):
            continue  # 全空行
        limits = {'组号': 20, '组名': 100, '学号': 50, '姓名': 50, '助教工号': 50, '是否组长': 10}
        if any(len(values[key]) > limit for key, limit in limits.items()):
            return [], [_err('', rowno, '单元格文字过长，请按模板填写')], [], []
        team_no, username = values["组号"], values["学号"]
        if not team_no:
            errors.append(_err("", rowno, "组号为空"))
            continue
        if not username:
            errors.append(_err(team_no, rowno, "学号为空"))
            continue

        g = groups.setdefault(
            team_no, {"team_no": team_no, "name": "", "ta_username": "", "members": [], "rows": []}
        )
        if not g["name"]:
            g["name"] = values["组名"]
        elif values["组名"] and g["name"] != values["组名"]:
            warnings.append(f"第 {rowno} 行组名与该组首行不一致，以首行为准")
        if not g["ta_username"]:
            g["ta_username"] = values["助教工号"]
        g["rows"].append(rowno)

        if any(m["username"] == username for m in g["members"]):
            errors.append(_err(team_no, rowno, f"学号 {username} 在组 {team_no} 中重复出现，该行已忽略"))
            continue
        if username in seen_student and seen_student[username] != team_no:
            warnings.append(f"学号 {username} 同时出现在组 {seen_student[username]} 与 {team_no}")
        seen_student.setdefault(username, team_no)
        g["members"].append(
            {"username": username, "real_name": values["姓名"], "is_leader": _is_leader(row[idx["是否组长"]])}
        )

    valid_groups: list[dict] = []
    skipped_team_nos: list[str] = []
    for g in groups.values():
        first_row = g["rows"][0]
        if not g["name"]:
            errors.append(_err(g["team_no"], first_row, "组名为空"))
            skipped_team_nos.append(g["team_no"])
            continue
        leader_count = sum(1 for m in g["members"] if m["is_leader"])
        if leader_count == 0:
            errors.append(_err(g["team_no"], first_row, "该组没有标记组长（「是否组长」须恰好一个为「是」）"))
            skipped_team_nos.append(g["team_no"])
            continue
        if leader_count > 1:
            errors.append(_err(g["team_no"], first_row, f"该组标记了 {leader_count} 个组长，只能有一个"))
            skipped_team_nos.append(g["team_no"])
            continue
        if not g["ta_username"]:
            errors.append(_err(g["team_no"], first_row, "助教工号为空"))
            skipped_team_nos.append(g["team_no"])
            continue
        valid_groups.append({k: g[k] for k in ("team_no", "name", "ta_username", "members", "rows")})

    return valid_groups, errors, warnings, skipped_team_nos
