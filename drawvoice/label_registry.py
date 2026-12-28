"""Host-owned names. No English interpretation or model authority in this module."""
import re

DEFAULTS = ("Box", "Stack", "Arrow", "Circle", "Text")
MAX_NUMBER = 999_999_999


def key(name):
    return " ".join(name.split()).casefold()


def counters():
    return {kind: 0 for kind in DEFAULTS}


def observe(values, name):
    """Reserve default-looking names even when explicitly supplied."""
    normalized = key(name)
    for kind in DEFAULTS:
        match = re.fullmatch(re.escape(kind.casefold()) + r"(?: ([1-9][0-9]{0,8}))?", normalized)
        if match:
            values[kind] = max(values.get(kind, 0), int(match[1] or 0) + 1)
            break


def allocate(values, occupied, kind):
    number = values[kind]
    while number <= MAX_NUMBER:
        name = kind if number == 0 else f"{kind} {number}"
        number += 1
        if key(name) not in occupied:
            values[kind] = number
            return name
    raise ValueError("Default label sequence exhausted.")


def seeded(board):
    values = dict(board.next_labels)
    for obj in (*board.nodes.values(), *board.edges.values()):
        observe(values, obj["label"])
    return values
