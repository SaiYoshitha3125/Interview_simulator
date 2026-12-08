"""AI Line-by-Line Code Reviewer & Refactoring Feedback Engine.
Inspects candidate AST for algorithmic bottlenecks, Pythonic anti-patterns, and edge-case risks."""
import ast
from typing import Any, Dict, List, Optional


def review_code_lines(code: str, ml_code: Optional[Dict[str, Any]] = None, reference_solution: str = "") -> Dict[str, Any]:
    """Return concrete line-numbered code review suggestions and refactoring tips."""
    src = (code or "").strip()
    if not src:
        return {"findings": [], "summary": "No code submitted to review.", "reference_solution": reference_solution or None}

    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return {
            "findings": [{"line": e.lineno or 1, "severity": "high", "category": "Syntax", "message": f"Syntax error: {e.msg}"}],
            "summary": "Fix syntax errors before algorithmic refactoring.",
            "reference_solution": reference_solution or None,
        }

    findings: List[Dict[str, Any]] = []
    seen_keys = set()

    def add(line: int, severity: str, category: str, message: str):
        key = (line, category)
        if key not in seen_keys:
            seen_keys.add(key)
            findings.append({"line": line, "severity": severity, "category": category, "message": message})

    def walk_loops(node: ast.AST, loop_depth: int = 0):
        is_loop = isinstance(node, (ast.For, ast.While, ast.AsyncFor))
        cur_depth = loop_depth + (1 if is_loop else 0)

        if is_loop and cur_depth >= 2:
            add(
                getattr(node, "lineno", 1),
                "high",
                "Complexity",
                "Nested loop detected (O(n^2)+). Consider pre-indexing with a dict/set or two-pointer scan to achieve O(n).",
            )

        if cur_depth >= 1:
            # Detect `x in some_list` linear membership checks inside loops
            if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                comp = node.comparators[0] if node.comparators else None
                if isinstance(comp, ast.Call) and isinstance(comp.func, ast.Name) and comp.func.id == "list":
                    add(node.lineno, "high", "Complexity", "Linear membership test on a list inside a loop. Convert to a `set` for O(1) lookups.")
                elif isinstance(comp, ast.Subscript):
                    add(node.lineno, "medium", "Complexity", "Membership check on a slice inside a loop copies memory on every iteration. Track seen elements in a `set` instead.")

            # Detect repeated string concatenation `s += ...` inside a loop
            if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and isinstance(node.value, (ast.Constant, ast.JoinedStr)):
                if isinstance(node.value, ast.JoinedStr) or isinstance(node.value.value, str):
                    add(node.lineno, "medium", "Performance", "Repeated string concatenation inside a loop can become O(n^2). Accumulate parts in a list and use `''.join(parts)`.")

            # Detect sorting inside a loop
            if isinstance(node, ast.Call):
                fn = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
                if fn in ("sort", "sorted"):
                    add(node.lineno, "high", "Complexity", f"Calling `{fn}()` inside a loop causes O(n^2 log n) time. Sort once before the loop or use `heapq`.")

        # Bare except
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            add(node.lineno, "medium", "Reliability", "Bare `except:` catches system exits and masks bugs. Catch specific exceptions (e.g., `ValueError`, `KeyError`).")

        # Unmemoized branching recursion
        if isinstance(node, ast.FunctionDef):
            rec_calls = [
                n for n in ast.walk(node)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == node.name
            ]
            has_memo = any(
                (isinstance(d, ast.Name) and "cache" in d.id.lower())
                or (isinstance(d, ast.Attribute) and "cache" in d.attr.lower())
                or (isinstance(d, ast.Call) and isinstance(d.func, (ast.Name, ast.Attribute)) and "cache" in ast.dump(d.func).lower())
                for d in node.decorator_list
            ) or any(isinstance(n, ast.Name) and n.id in ("memo", "cache", "dp") for n in ast.walk(node))
            if len(rec_calls) >= 2 and not has_memo:
                add(
                    node.lineno,
                    "high",
                    "Dynamic Programming",
                    f"Function `{node.name}` makes {len(rec_calls)} recursive calls without memoization (exponential O(2^n)). Add `@functools.lru_cache` or bottom-up DP.",
                )

            # Check for unused local assignments
            assigned = {
                n.id: n.lineno for n in ast.walk(node)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and not n.id.startswith("_")
            }
            loaded = {
                n.id for n in ast.walk(node)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
            }
            for var, ln in assigned.items():
                if var not in loaded and var != node.name:
                    add(ln, "low", "Cleanliness", f"Variable `{var}` is assigned but never used.")

        for child in ast.iter_child_nodes(node):
            walk_loops(child, cur_depth)

    walk_loops(tree, 0)
    findings.sort(key=lambda x: ({"high": 0, "medium": 1, "low": 2}.get(x["severity"], 3), x["line"]))

    big_o = (ml_code or {}).get("big_o", "")
    qual = (ml_code or {}).get("quality_score")
    if not findings:
        summary = f"Clean implementation{f' ({big_o}, quality {qual}/100)' if big_o else ''}. No structural anti-patterns detected."
    else:
        hi = sum(1 for f in findings if f["severity"] == "high")
        summary = f"Found {len(findings)} refactoring suggestion(s)" + (f" ({hi} high-impact)" if hi else "") + "."

    return {
        "findings": findings[:8],
        "summary": summary,
        "reference_solution": reference_solution.strip() or None,
    }
