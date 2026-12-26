"""Single model-first drawing contract. The local worker returns text, never edits."""
from __future__ import annotations

from dataclasses import dataclass
import json
import uuid

from . import experiment_d
from .board import require
from .gemma_wire import GEMMA_COMMAND_KIND, REQUEST_ID

# Retain the verified prompt bound for the pinned 4096-token runtime.
PROMPT_BYTES = 4096 - 512 - 256


@dataclass(frozen=True)
class Binding:
    document: str
    session: str | int | None
    turn: int
    revision: int
    selection_generation: int


@dataclass(frozen=True)
class PlannerRequest:
    binding: Binding
    transcript: str
    wire: str
    board_key: str
    kind: str
    request_id: str


@dataclass(frozen=True)
class PlannerDecision:
    status: str
    document: dict | None
    message: str
    canonical_text: str | None = None


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _board_key(board):
    # Compact model context omits geometry; freshness still covers it and ID allocation.
    return _json([board.snapshot(), board.next_ids])


def make_gemma_request(transcript, board, binding):
    """Model-first: only transport limits and freshness, never a semantic routing decision."""
    require(isinstance(binding, Binding) and binding.revision == board.revision,
            "Drawing changed; repeat the request.")
    require(type(transcript) is str and 0 < len(transcript) <= 600 and transcript.strip()
            and all(c.isprintable() for c in transcript), "Use a shorter single-line request.")
    context = {"transcript": transcript, "visible_labels": [n["label"] for n in board.nodes.values()]}
    if board.edges:
        indexes = {k:i for i,k in enumerate(board.nodes)}
        context["visible_edges"] = [[indexes[e["from"]],indexes[e["to"]],e["heads"]]
                                    for e in board.edges.values()]
    wire = _json(context)
    require(len(wire.encode()) + len(experiment_d.SYSTEM.encode()) <= PROMPT_BYTES,
            "The visible board does not fit the local model context.")
    return PlannerRequest(binding, transcript, wire, _board_key(board), GEMMA_COMMAND_KIND, uuid.uuid4().hex)


# Historical diagnostic source imports use the same live contract, not another mode.
make_d_request = make_gemma_request


def check_request(request):
    require(type(request) is PlannerRequest and request.kind==GEMMA_COMMAND_KIND
            and type(request.request_id) is str and REQUEST_ID.fullmatch(request.request_id),
            "Expected a current Gemma drawing request.")


def messages(request):
    check_request(request)
    return experiment_d.SYSTEM, request.wire


def resolve_response(request, raw, board, current):
    check_request(request)
    require(request.binding==current and request.binding.revision==board.revision
            and request.board_key==_board_key(board),
            "This proposal no longer matches the visible board or selection.")
    canonical, doc=experiment_d.compile_reply(request.transcript, raw, board)
    if doc is None:
        return PlannerDecision("abstain", None, "No clear supported drawing instruction.")
    return PlannerDecision("proposal", doc, canonical, canonical)
