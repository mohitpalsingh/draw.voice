"""Offline fixture only: no live entrypoint, no model launch, inject approval."""
from pathlib import Path
import os
from tempfile import NamedTemporaryFile
from copy import deepcopy
from drawvoice.controller import GEMMA_TIMEOUT_SECONDS, UNRECOGNIZED_REQUEST
from drawvoice.export import svg
REPEAT=UNRECOGNIZED_REQUEST

def write_atomic(path,data):
    tmp=None
    try:
        with NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,prefix='.drawvoice-',delete=False) as f:
            tmp=Path(f.name); f.write(data)
        os.replace(tmp,path)
        tmp=None
    finally:
        if tmp:tmp.unlink(missing_ok=True)

def run_client(lines,controller,planner,present_and_confirm,publish,output,notify):
    """Injected planner is already owned, ready and exclusive. No listener, second worker or text fallback.
    Direct UI review/publish return booleans, not text from the same stdin stream.
    """
    if not controller.whole_turn or not planner or not planner.ready:
        notify("A ready app-owned Gemma session is required. Nothing was published.");return 2
    published=skipped=0
    for line in lines:
        source=line.removesuffix('\n').removesuffix('\r')
        if not controller.submit(source):notify(REPEAT);skipped+=1;continue
        req=controller.route(controller.advance(),worker_ready=planner.ready)
        while req:
            deadline=controller.model_deadline(req)
            remaining=min(GEMMA_TIMEOUT_SECONDS,deadline-controller.clock()) if deadline is not None else 0.
            if remaining<=0:
                controller.expire_model();break
            try:raw=planner.infer(req,timeout=remaining)
            except Exception:
                controller.model_result(req,None,"Unavailable")
                break
            controller.model_result(req,raw)
            req=controller.take_model_retry()
        preview=controller.reviewable_proposal()
        if preview:
            controller.proposal_presented(preview)
            if not present_and_confirm(preview.rows) or not controller.approve_proposal(preview):
                controller.proposal=controller._presented_proposal=None
                skipped+=1;continue
            if preview.document=="control:STOP":
                return 1 if skipped else 0
        if controller.request_export:
            run,approval=controller.take_export_request()
            if not run or approval is None:
                skipped+=1;continue
            rendered=svg(controller.board)
            allowed=publish(output,controller.board.revision,rendered)
            if not allowed or not controller.export_still_current(approval):
                skipped+=1;continue
            try:write_atomic(output,rendered)
            except OSError:
                notify("Export could not be written; no drawing changed.")
                return 2
            published+=1;continue
        if not controller.staged:
            notify(controller.status if controller.last_model_diagnostic and controller.last_model_diagnostic.reason=='worker-unavailable' else REPEAT);skipped+=1;continue
        token,candidate,_=controller.staged
        rendered=svg(candidate)
        # Preview the complete candidate and its revision before any commit.
        # A refusal cannot enter history or silently reappear in a later SVG.
        if not controller.preflight_frame(token):
            notify(REPEAT);skipped+=1;continue
        if not publish(output,candidate.revision,rendered):
            controller.ack(token,error="Publication declined.")
            skipped+=1;continue
        # Consent can take longer than the original model transaction budget.
        board=controller.board
        state=controller.__dict__.copy()
        board_state=deepcopy(board.__dict__)
        if not controller.ack(token):
            notify(REPEAT);skipped+=1;continue
        try:
            write_atomic(output,rendered)
        except OSError:
            # This fixture is single-threaded and owns the isolated controller.
            # Restore both board and controller on failure; never read another line.
            board.__dict__.clear();board.__dict__.update(board_state)
            controller.__dict__.clear();controller.__dict__.update(state)
            controller.ack(token,error="Local I/O failed.")
            notify("Export could not be written; no drawing changed.")
            return 2
        published+=1
    return 1 if skipped else 0

