"""Explicit local documents. Only the published graph crosses the file boundary."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from .board import Board, DIRECTIONS, LIMIT, POSITION_LIMIT, Rejected, check_placement, check_semantic_edges, color, identifier, label, require
from . import label_registry
from .export import svg
from .geometry import build_geometry


FORMAT = "draw.voice"
VERSION = 4
MAX_BYTES = 128 * 1024
MAX_COUNTER = 2**53 - 1
NODE = ("kind", "label", "x", "y", "instances", "color")
EDGE = ("from", "to", "heads", "direction", "label", "color")


def _keys(obj, names):
    require(type(obj) is dict and set(obj) == set(names), "Invalid or unexpected diagram fields.")


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate diagram field.")
        result[key] = value
    return result


def _nonfinite(value):
    raise Rejected("Coordinates must be finite numbers.")


def _validate(doc):
    require(type(doc) is dict and type(doc.get("version")) is int and doc["version"] in (1, 2, 3, VERSION), "Unsupported diagram version.")
    common = ("format", "version", "revision", "next_ids", "last", "nodes", "edges")
    extra = () if doc["version"] == 1 else ("next_labels",)
    if doc["version"] == 4:
        extra += ("auto_nodes",)
    _keys(doc, (*common, *extra))
    require(doc["format"] == FORMAT, "Not a draw.voice diagram.")
    require(_integer(doc["revision"], 0, MAX_COUNTER), "Invalid document revision.")
    counters = doc["next_ids"]
    _keys(counters, ("n", "e"))
    require(all(_integer(v, 1, MAX_COUNTER) for v in counters.values()), "Invalid ID sequence.")
    board = Board(revision=doc["revision"], next_ids=dict(counters))
    for group, target, attributes, limit in (
        ("nodes", board.nodes, NODE, LIMIT), ("edges", board.edges, EDGE, 48)
    ):
        rows = doc[group]
        require(type(rows) is list and len(rows) <= limit, "Invalid or oversized diagram.")
        for row in rows:
            # The new optional field is valid only in the new format. Legacy
            # labels (even blank, duplicate or caption-like) are never inferred
            # or split. Mixed v3 files carry unchanged rows for legacy edges.
            attrs = attributes
            if group == "edges" and doc["version"] >= 3 and type(row) is dict and "caption" in row:
                attrs = (*attributes, "caption")
            _keys(row, ("id", *attrs))
            key = identifier(row["id"])
            require(key not in board.nodes and key not in board.edges, "Duplicate object ID.")
            numbered = re.fullmatch(r"([ne])([0-9]{1,9})", key)
            require(not numbered or int(numbered[2]) < counters[numbered[1]], "ID sequence went backwards.")
            color(row["color"])
            label(row["label"], empty=(group == "edges"))
            if group == "nodes":
                require(row["kind"] in ("box", "circle", "text"), "Unknown diagram shape.")
                require(_integer(row["instances"], 1, 12) and
                        (row["kind"] == "box" or row["instances"] == 1), "Invalid stack.")
                # Reject bool, huge integers, NaN and infinity before doing arithmetic.
                require(all(type(row[a]) in (int, float) and -POSITION_LIMIT <= row[a] <= POSITION_LIMIT
                            for a in ("x", "y")), "Invalid diagram position.")
            else:
                a, b = identifier(row["from"]), identifier(row["to"])
                require(a != b and a in board.nodes and b in board.nodes, "Invalid connector endpoints.")
                require(row["heads"] in ("none", "end", "both") and
                        row["direction"] in ("auto", *DIRECTIONS), "Invalid connector style.")
                if "caption" in attrs:
                    label(row["caption"])
                    label(row["label"])
            target[key] = {a: row[a] for a in attrs}
    latest = doc["last"]
    require((not board.nodes and latest is None) or
            (type(latest) is str and latest in board.nodes), "Invalid last object.")
    board.last = latest
    if doc["version"] >= 2:
        seq = doc["next_labels"]
        _keys(seq, label_registry.DEFAULTS)
        require(all(_integer(v, 0, label_registry.MAX_NUMBER + 1) for v in seq.values()), "Invalid label sequence.")
        board.next_labels = dict(seq)
        require(label_registry.seeded(board) == seq, "Label sequence went backwards.")
    else:
        board.next_labels = label_registry.seeded(board)
    if doc["version"] == 4:
        auto = doc["auto_nodes"]
        require(type(auto) is list and len(auto)<=len(board.nodes)
                and all(type(i) is str and i in board.nodes and board.nodes[i]["kind"]=="box" for i in auto)
                and auto==sorted(set(auto)), "Invalid automatic placement provenance.")
        board.auto_nodes = frozenset(auto)
    # Older files have no trustworthy placement provenance; hold every
    # loaded position fixed rather than inferring it from its coordinates.
    check_semantic_edges(board.nodes, board.edges)
    check_placement(board.nodes, board.edges)
    build_geometry(board)
    return board


def _document(board):
    require(isinstance(board, Board) and not hasattr(board, "_staged_by"), "Save only the visible board.")
    board._position_integrity()
    def rows(items, attrs):
        return [{"id": key, **{a: value[a] for a in attrs}} for key, value in items.items()]
    # Ordered rows preserve creation order (including “previous box”) and routing order.
    # Never include command history, UI state, model data or microphone content.
    edges = rows(board.edges, EDGE)
    for row in edges:
        edge = board.edges[row["id"]]
        if "caption" in edge:
            row["caption"] = edge["caption"]
    # Keep ordinary boards readable by v2 applications until they actually
    # use the extra field. Never silently downgrade a captioned document.
    require(type(board.auto_nodes) is frozenset and board.auto_nodes<=board.nodes.keys(),
            "Invalid automatic placement provenance.")
    version = VERSION if board.auto_nodes else 3 if any("caption" in row for row in edges) else 2
    document={"format": FORMAT, "version": version, "revision": board.revision,
            "last": board.last, "next_ids": dict(board.next_ids), "next_labels": label_registry.seeded(board),
            "nodes": rows(board.nodes, NODE), "edges": edges}
    if version==VERSION:
        document["auto_nodes"]=sorted(board.auto_nodes)
    return document


def _atomic_write(path, data):
    """Before replacement a failure always leaves the last complete file intact."""
    path = Path(path)
    temp = None
    replaced = False
    try:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            pass
        else:
            require(stat.S_ISREG(mode), "Choose a regular file, not an alias or device.")
        fd, temp = tempfile.mkstemp(prefix=".drawvoice-", dir=path.parent)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        temp = None
        replaced = True
        dirfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    except OSError as exc:
        if replaced:
            raise Rejected("File replaced, but disk durability was not confirmed. Save again.") from exc
        raise Rejected("Could not save here. The previous file was not changed.") from exc
    finally:
        if temp is not None:
            try:
                os.unlink(temp)
            except FileNotFoundError:
                pass


def save_board(path, board):
    """Save one acknowledged revision to the explicitly chosen local file."""
    doc = _document(board)
    _validate(doc)
    data = (json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")
    require(len(data) <= MAX_BYTES, "Diagram exceeds the file size limit.")
    _atomic_write(path, data)


def load_board(path):
    """Validate an isolated document. No open, rejection or preview mutates the live session."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode), "Open a regular diagram file.")
            require(info.st_size <= MAX_BYTES, "Diagram exceeds the file size limit.")
            with os.fdopen(fd, "rb", closefd=False) as handle:
                data = handle.read(MAX_BYTES + 1)
        finally:
            os.close(fd)
        require(len(data) <= MAX_BYTES, "Diagram exceeds the file size limit.")
    except OSError as exc:
        raise Rejected("Could not open that local diagram.") from exc
    try:
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)
    except Rejected:
        raise
    except (ValueError, RecursionError) as exc:
        raise Rejected("Invalid UTF-8 JSON diagram.") from exc
    return _validate(doc)


def export_svg(path, board):
    """Export the same canonical graph layout, independent of camera/selection."""
    require(not hasattr(board, "_staged_by"), "Export only the visible board.")
    _atomic_write(path, svg(board).encode("utf-8"))
