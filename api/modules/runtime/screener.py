"""Server-side screener condition evaluator.

Mirrors the runner's show_when evaluator (runner/src/App.tsx) so that
disqualification and quota rules produce the same verdict the panelist saw.

Condition grammar:
    {"question_code": "q1", "op": "eq|ne|gt|gte|lt|lte|contains|in", "value": ...}
    {"and": [...conditions]}
    {"or":  [...conditions]}

Answers are keyed by question code; value extracted as text > numeric >
integer > bool (first response value per question).
"""
from typing import Any


def extract_scalar(row: dict[str, Any]) -> Any:
    """Pick the scalar answer from a response_values row, same priority as the runner."""
    for col in ("text_value", "numeric_value", "integer_value", "bool_value"):
        if row.get(col) is not None:
            return row[col]
    return None


def _as_str(v: Any) -> str:
    # JS String(true) is "true" — match the runner's coercion for booleans
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _as_float(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


def eval_condition(cond: dict[str, Any], answers: dict[str, Any]) -> bool:
    if "and" in cond:
        return all(eval_condition(c, answers) for c in cond["and"])
    if "or" in cond:
        return any(eval_condition(c, answers) for c in cond["or"])

    op = cond.get("op")
    value = cond.get("value")
    actual = answers.get(str(cond.get("question_code")))
    if actual is None:
        return False

    num = _as_float(actual)
    rhs = _as_float(value)

    if op == "eq":
        return _as_str(actual) == _as_str(value)
    if op == "ne":
        return _as_str(actual) != _as_str(value)
    if op in ("gt", "gte", "lt", "lte"):
        if num is None or rhs is None:
            return False
        return {"gt": num > rhs, "gte": num >= rhs, "lt": num < rhs, "lte": num <= rhs}[op]
    if op == "contains":
        return _as_str(value) in _as_str(actual)
    if op == "in":
        return isinstance(value, list) and _as_str(actual) in [_as_str(v) for v in value]
    return True
