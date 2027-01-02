"""Copyable, content-free diagnostics for the currently launched application."""
import re


def diagnostic_receipt(identity, diagnostic=None, *, mode="unknown", model_state="unknown"):
    """Never include the utterance, model reply, board contents, or exception text.

    The pinned checksum is verified by the worker before it reports ready. It is
    not a claim of verification if the worker never finished startup.
    """
    channel = getattr(diagnostic, "input_channel", "unknown")
    channel = channel if channel in {"typed", "voice"} else "unknown"
    safe_mode = mode if mode in {"commands", "describe"} else "unknown"
    safe_state = model_state if model_state in {"cold", "starting", "ready", "busy", "failed",
                                                "closed", "unavailable"} else "unknown"
    record = identity.receipt(mode=safe_mode, input_channel=channel, model_state=safe_state)
    reason = getattr(diagnostic, "reason", None)
    attempt = getattr(diagnostic, "attempt", None)
    record["schema"] = "drawvoice.diagnostic/v1"
    stage = getattr(diagnostic, "stage", None)
    if diagnostic is None and safe_state in {"cold", "starting", "ready", "busy", "failed", "closed", "unavailable"}:
        stage, reason = "startup", "worker-" + safe_state
    record["stage"] = stage if stage in {"startup", "input", "dispatch", "model", "presentation"} else "unknown"
    record["attempt"] = attempt if type(attempt) is int and 0 < attempt <= 3 else None
    record["reason"] = reason if type(reason) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,47}", reason) else "unknown"
    record["attempt_mode"] = getattr(diagnostic, "mode", None) if getattr(diagnostic, "mode", None) in {"commands", "describe"} else "unknown"
    record["worker_verified_model_sha256"] = (record.get("model_expected_sha256", "unknown")
                                                if safe_state in {"ready", "busy"} else "unknown")
    return record
