"""Data-only wire contract shared by the host and the standalone local worker."""
import re

GEMMA_COMMAND_KIND = "gemma_command"
REQUEST_ID = re.compile(r"[a-f0-9]{32}\Z")
SCHEMA = {"type":"object", "properties":{"command":{"type":"string","maxLength":180}},
          "required":["command"], "additionalProperties":False}


TRANSACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "v": {"type": "string", "enum": ["plan", "clarify", "none"]},
        "ops": {"type": "array", "items": {"type": "string", "maxLength": 180},
                "maxItems": 8},
    },
    "required": ["v", "ops"], "additionalProperties": False,
}


def check_worker_message(message):
    """Only one correlated structured text request can reach inference."""
    if (type(message) is not dict or set(message)!={"kind","request_id","system","user","schema"}
            or message["kind"]!=GEMMA_COMMAND_KIND
            or type(message["request_id"]) is not str or not REQUEST_ID.fullmatch(message["request_id"])
            or type(message["system"]) is not str or type(message["user"]) is not str
            or message["schema"] not in (SCHEMA, TRANSACTION_SCHEMA)):
        raise ValueError("Invalid drawing request wire format")
