"""Small JSON AST, interpreted without eval or executable expressions."""
from .domain import fail

LEVELS = {"routine", "priority", "urgent"}
GROUPS = {"image_risk", "symptom", "history"}
RISKS = {"low", "medium", "high"}

def invalid():
    fail(422, "INVALID_RULESET", "Invalid ruleset or missing final default")

def validate(node, depth=0):
    if depth > 8 or not isinstance(node, dict) or len(node) != 1:
        invalid()
    op, value = next(iter(node.items()))
    if op in ("all", "any") and isinstance(value, list) and 1 <= len(value) <= 12:
        for child in value:
            validate(child, depth+1)
    elif op == "not":
        validate(value, depth+1)
    elif op in GROUPS and isinstance(value, str) and 1 <= len(value) <= 64:
        if op == "image_risk" and value not in RISKS:
            invalid()
    else:
        invalid()

def validate_rules(rules):
    names = set()
    if not 1 <= len(rules) <= 30 or rules[-1].when is not None:
        invalid()
    for index, row in enumerate(rules):
        if row.name in names or row.level not in LEVELS or (row.when is None and index != len(rules)-1):
            invalid()
        names.add(row.name)
        if row.when is not None:
            validate(row.when)

def matches(node, facts):
    if node is None:
        return True
    op, value = next(iter(node.items()))
    if op == "all":
        return all(matches(child, facts) for child in value)
    if op == "any":
        return any(matches(child, facts) for child in value)
    if op == "not":
        return not matches(value, facts)
    return value in facts[op]

def evaluate(rules, facts):
    for row in rules:
        if matches(row["when"], facts):
            return row["level"], row["name"]
    invalid()
