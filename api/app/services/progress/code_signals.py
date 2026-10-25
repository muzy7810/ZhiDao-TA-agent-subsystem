"""有界静态语法证据。只输出导入、定义名称与诊断，不执行源码/Notebook输出。"""
import ast
import json
import re
from pathlib import PurePosixPath


def notebook_code(content):
    notebook = json.loads(content)
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
        raise ValueError("Notebook缺少cells")
    parts = []
    for cell in notebook["cells"]:
        if isinstance(cell, dict) and cell.get("cell_type") == "code":
            source = cell.get("source", [])
            if isinstance(source, list) and all(isinstance(s, str) for s in source):
                parts.append("".join(source))
            elif isinstance(source, str):
                parts.append(source)
    python_parts=[]
    for part in parts:
        first=part.lstrip().splitlines()[0] if part.strip() else ''
        if first.startswith('%%') and first.split()[0] not in {'%%time','%%timeit','%%capture','%%prun'}:
            continue  # 不把bash/SQL等非Python魔法单元当成Python源码，更不执行它。
        python_parts.append('\n'.join(line for line in part.splitlines() if not line.lstrip().startswith(('%','!','?'))))
    return "\n".join(python_parts)


def inspect_code(path, content):
    snippet = content[:100000]
    result = {"path": path, "imports": [], "definitions": [], "syntax_status": "not_checked",
              "truncated": len(content) > len(snippet), "has_implementation": False}
    if path.lower().endswith((".py", ".ipynb")):
        try:
            tree = ast.parse(snippet)
            # Imports, comments, docstrings, ellipses and pass-only definitions are
            # useful scaffolding, but cannot earn implementation/test structure points.
            result["has_implementation"] = any(
                isinstance(n, (ast.Assign, ast.AugAssign, ast.For, ast.AsyncFor, ast.While,
                               ast.If, ast.Try, ast.With, ast.AsyncWith, ast.Raise, ast.Assert))
                or isinstance(n, ast.AnnAssign) and n.value is not None
                or isinstance(n, ast.Return) and n.value is not None
                or isinstance(n, ast.Expr) and not isinstance(n.value, ast.Constant)
                for n in ast.walk(tree)
            )
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    result["definitions"].append(node.name[:80])
                elif isinstance(node, ast.Import):
                    result["imports"].extend(n.name[:80] for n in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    result["imports"].append(node.module[:80])
            result["syntax_status"] = "parsed"
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            result["syntax_status"] = "incomplete" if result["truncated"] else "parse_error"
    else:
        # No language compiler is invoked. Remove common standalone comment-only
        # files; other non-Python files remain explicitly syntax-not-checked.
        stripped = re.sub(r"/\*.*?\*/|<!--.*?-->", "", snippet, flags=re.S)
        stripped = "\n".join(line for line in stripped.splitlines()
                              if not line.lstrip().startswith(("//", "#", "--")))
        result["has_implementation"] = bool(stripped.strip())
    result["imports"] = sorted(set(result["imports"]))[:20]
    result["definitions"] = result["definitions"][:30]
    result["ml_structure"] = bool(re.search(r"(?:train|model|finetun|prun|quantiz|recommend|agent|baseline|evaluat)", path, re.I)
        or any(m.split(".")[0] in {"torch", "tensorflow", "sklearn", "transformers", "keras"} for m in result["imports"]))
    if set(PurePosixPath(path.lower()).parts) & {"test", "tests", "__tests__"} or PurePosixPath(path).name.startswith("test_"):
        result["ml_structure"] = False
    return result
