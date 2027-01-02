"""Opt-in public native smoke of the stock app. Not visual or release signoff."""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import threading
import time

from drawvoice.voice import VoiceEvent
from drawvoice import label_registry
from drawvoice.runtime_guard import DESKTOP_RESERVE, host_sample


class InjectedVoice:
    """Synthetic finals only; never opens an audio device."""
    def __init__(self):
        self.events = deque()
        self.session = 0
        self.running = False
    def start(self):
        self.stop()
        self.running = True
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session
    def stop(self):
        self.running = False
        self.events.clear()
        self.session += 1
    def poll(self):
        result = tuple(self.events)
        self.events.clear()
        return result
    def final(self, number, text):
        if not self.running:
            raise RuntimeError("Synthetic voice session is not active")
        self.events.append(VoiceEvent(self.session, "final", number, text))


CLEANUP_GRACE = 5.0

STEPS = (
    ("text", "draw a box labelled ram", (("ram",1),), ()),
    ("undo", None, (), ()),
    ("text", "draw a stacked box with label DB", (("DB",3),), ()),
    ("undo", None, (), ()),
    ("text", "draw a box labelled ram", (("ram",1),), ()),
    ("text", "draw a stacked box with label DB", (("ram",1),("DB",3)), ()),
    ("link", "Connect ram to DB.", (("ram",1),("DB",3)), (("ram","DB"),)),
    ("undo", None, (("ram",1),("DB",3)), ()),
    ("undo", None, (("ram",1),), ()),
    ("undo", None, (), ()),
)


def graph_matches(board, nodes, edges):
    actual = sorted((n["label"], n["instances"]) for n in board.nodes.values()
                    if n["kind"] == "box")
    if len(actual) != len(board.nodes) or actual != sorted(nodes):
        return False
    links = []
    for e in board.edges.values():
        if e["heads"] != "end" or "caption" in e:
            return False
        links.append((board.nodes[e["from"]]["label"], board.nodes[e["to"]]["label"]))
    return sorted(links) == sorted(edges)


def exact_link_preview(board, proposal):
    """Require the exact document AND the actual visible rows."""
    if proposal is None:
        return False
    try:
        ids = {n["label"]:i for i,n in board.nodes.items()}
        if len(ids) != len(board.nodes) or "ram" not in ids or "DB" not in ids:
            return False
        occupied = {label_registry.key(o["label"]) for o in (*board.nodes.values(), *board.edges.values())}
        handle = label_registry.allocate(label_registry.seeded(board), occupied, "Arrow")
        number = board.next_ids["e"]
        while f"e{number}" in board.nodes or f"e{number}" in board.edges:
            number += 1
        op = {"op":"connect", "id":f"e{number}", "from":ids["ram"], "to":ids["DB"],
              "heads":"end", "label":handle}
        document = json.loads(proposal.document)
        return (document == {"revision":board.revision, "ops":[op]} and
                tuple(proposal.rows) == ("Existing box: ram", "Existing box: DB",
                                         f"{handle}: ram → DB"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def read_front_frame(canvas, frame):
    """Read the verified owned window's front buffer at physical backing size."""
    from ctypes import byref
    from PIL import Image
    from pyglet import gl
    from drawvoice.endpoint_canvas import observe_frame
    current = observe_frame(canvas)
    if current is None or current != frame or not frame.same_owned_focus(current):
        raise ValueError("Owned drawable changed before capture.")
    width,height = frame.drawable[-2:]
    if not (type(width) is int and type(height) is int and 0 < width <= 4096 and 0 < height <= 4096):
        raise ValueError("Invalid backing dimensions.")
    def integer(kind):
        value=gl.GLint()
        gl.glGetIntegerv(kind,byref(value))
        return value.value
    binding=integer(gl.GL_READ_FRAMEBUFFER_BINDING)
    read_buffer=integer(gl.GL_READ_BUFFER)
    pack_fields=(gl.GL_PACK_ALIGNMENT, gl.GL_PACK_ROW_LENGTH,
                 gl.GL_PACK_SKIP_ROWS, gl.GL_PACK_SKIP_PIXELS)
    pack={key:integer(key) for key in pack_fields}
    pack_buffer=integer(gl.GL_PIXEL_PACK_BUFFER_BINDING)
    pixels=(gl.GLubyte*(width*height*4))()
    try:
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER,0)
        gl.glReadBuffer(gl.GL_FRONT)
        gl.glBindBuffer(gl.GL_PIXEL_PACK_BUFFER,0)
        for key in pack_fields:
            gl.glPixelStorei(key,1 if key==gl.GL_PACK_ALIGNMENT else 0)
        gl.glReadPixels(0,0,width,height,gl.GL_RGBA,gl.GL_UNSIGNED_BYTE,pixels)
        if gl.glGetError()!=gl.GL_NO_ERROR:
            raise ValueError("Owned front-buffer read failed.")
    finally:
        for key,value in pack.items():
            gl.glPixelStorei(key,value)
        gl.glBindBuffer(gl.GL_PIXEL_PACK_BUFFER,pack_buffer)
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER,binding)
        gl.glReadBuffer(read_buffer)
    if observe_frame(canvas)!=frame:
        raise ValueError("Owned drawable changed during capture.")
    return Image.frombytes("RGBA",(width,height),bytes(pixels),"raw","RGBA",0,-1)


def click_control(canvas, name):
    """Dispatch one stock press and release at the actual unique painted hit box."""
    bounds = canvas.buttons.get(name)
    if not bounds or len(bounds) != 4:
        return False
    left, right, bottom, top = bounds
    x,y=(left+right)/2,(bottom+top)/2
    hits=[key for key,(l,r,b,t) in canvas.buttons.items() if l<=x<=r and b<=y<=t]
    if hits != [name]:
        return False
    canvas.on_mouse_press((x,y,0.),1,0)  # pyglet mouse.LEFT == 1
    canvas.on_mouse_release((x,y,0.),1,0)
    return True


def _cleanup_watchdog_ok(receipt, physical_bytes):
    """Same closed receipt shape, counters and row bounds as the native matrix."""
    numbers=("samples","peak_worker_rss_bytes","min_host_headroom_proxy_bytes","max_swap_growth_bytes")
    keys=set(numbers)|{"reason","released","cleanup_unconfirmed","finished","retiring","recent_samples"}
    if (type(physical_bytes) is not int or physical_bytes<=0 or type(receipt) is not dict
            or set(receipt)!=keys or any(type(receipt[k]) is not int for k in numbers)):
        return False
    count,peak,minimum,growth=(receipt[k] for k in numbers)
    rows=receipt["recent_samples"]
    if not (count>0 and peak>0 and 4*peak<=3*physical_bytes
            and DESKTOP_RESERVE<=minimum<=physical_bytes and growth==0
            and receipt["reason"] is None and receipt["released"] is True
            and receipt["cleanup_unconfirmed"] is False
            and receipt["finished"] is True and receipt["retiring"] is True
            and type(rows) is list and len(rows)==min(count,32)):
        return False
    from drawvoice.runtime_watchdog import MAX_SAMPLE_AGE
    row_keys={"elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"}
    headrooms=[];rss_values=[];previous_elapsed=-1
    for row in rows:
        if type(row) is not dict or set(row)!=row_keys:
            return False
        elapsed,headroom,swap,pressure,rss=(row[k] for k in
            ("elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"))
        if (any(type(v) is not int for v in (elapsed,headroom,swap,pressure))
                or elapsed<0 or elapsed<=previous_elapsed
                or (previous_elapsed>=0 and elapsed-previous_elapsed>MAX_SAMPLE_AGE*1000)
                or not DESKTOP_RESERVE<=headroom<=physical_bytes or swap>0 or pressure!=1
                or (rss is not None and (type(rss) is not int or rss<=0 or 4*rss>3*physical_bytes))):
            return False
        previous_elapsed=elapsed
        headrooms.append(headroom)
        if rss is not None:rss_values.append(rss)
    return (bool(rss_values) and minimum<=min(headrooms) and peak>=max(rss_values)
            and (count>32 or peak==max(rss_values)))


class NativeSmoke:
    def __init__(self, voice, evidence_dir, *, memory_probe=host_sample):
        self.voice = voice
        self.evidence_dir = Path(evidence_dir)
        self.memory_probe = memory_probe
        self.baseline = memory_probe()
        if (self.baseline["pressure_level"] != 1
                or self.baseline["host_headroom_proxy_bytes"] < DESKTOP_RESERVE):
            raise RuntimeError("Memory preflight denied this smoke.")
        self.started = time.monotonic()
        self.last_memory_check = self.started
        self.step_started = None
        self.worker_ready_at = None
        self.startup_status = {}
        self.last_startup_sample = float("-inf")
        self.failure_detail = {}
        self.public_replies = []
        self.channel = self.index = self.voice_turn = 0
        self.issued = self.approved = self.done = False
        self.failure = None
        self.records = []
        self.last_revision = 0
        self.preview = None
        self.worker = None
        self.planner = None
        self._worker_lock = threading.Lock()
        self._worker_closing = False
        self.owner_frame = self.last_frame = self.issued_frame = self.preview_frame = None
        self.history = []
        self.previous_graph = ({}, {})
        self.identities = {}
        self.seen_ids = set()
        self.live_ids = set()
        self.images = []

    def bind_planner(self, planner):
        """Capture the stock owner before worker Popen, even before first tick."""
        with self._worker_lock:
            if self._worker_closing or (self.planner is not None and self.planner is not planner):
                raise RuntimeError("Closed or second planner is not allowed in this smoke.")
            self.planner = planner

    def bind_worker(self, proc):
        """Inert test observation; real Popen uses the atomic spawn boundary."""
        with self._worker_lock:
            if self._worker_closing or self.worker is not None:
                raise RuntimeError("Closed or second worker is not allowed in this smoke.")
            self.worker = proc

    def spawn_worker(self, factory, *args, **kwargs):
        # Registration and closing must be mutually exclusive. Holding this
        # lock through Popen prevents cleanup snapshotting None while an
        # unregistered worker is actually being created.
        with self._worker_lock:
            if self._worker_closing or self.worker is not None or self.planner is None:
                raise RuntimeError("Unbound, closed or second smoke worker refused.")
            self.worker=factory(*args,**kwargs)
            return self.worker

    def observe_public_reply(self, request, raw):
        """Keep bounded replies only for the current synthetic public fixture."""
        if (self.done or self.index>=len(STEPS) or type(raw) is not str
                or STEPS[self.index][0] not in ("text","link")
                or getattr(request,"transcript",None)!=STEPS[self.index][1]):
            return
        encoded=raw.encode("utf-8",errors="replace")
        self.public_replies.append({"channel":self.channel,"step":self.index+1,
            "attempt":getattr(request,"attempt",None),"reply":encoded[:1024].decode("utf-8",errors="replace"),
            "truncated":len(encoded)>1024})
        self.public_replies=self.public_replies[-3:]

    def record_failure_detail(self, canvas, planner, frame, suffix):
        """Record state flags and enum diagnostics, never transcript or model text."""
        ctl=canvas.controller
        def diagnostic(value):
            return ({k:getattr(value,k,None) for k in ("mode","attempt","reason","stage","input_channel")}
                    if value is not None else None)
        self.failure_detail={"channel":self.channel,"step":self.index+1,
            "worker_state":planner.state,"worker_bound":planner.proc is self.worker,
            "model_request":ctl.model_request is not None,"staged":bool(ctl.staged),
            "proposal":ctl.reviewable_proposal() is not None,
            "draft_present":bool(canvas.draft),"input_rejected":bool(canvas.input_rejected),
            "issued":self.issued,"approved":self.approved,"pending":bool(getattr(ctl,"pending",None)),
            "frame_sequence":getattr(frame,"sequence",None),
            "issued_frame_sequence":getattr(self.issued_frame,"sequence",None),
            "revision":ctl.board.revision,"previous_revision":self.last_revision,
            "nodes":len(getattr(ctl.board,"nodes",{})),"edges":len(getattr(ctl.board,"edges",{})),
            "diagnostic":diagnostic(ctl.last_diagnostic),
            "model_diagnostic":diagnostic(ctl.last_model_diagnostic)}
        try:
            self.capture(canvas,frame,f"c{self.channel}-s{self.index}-{suffix}")
        except (OSError,ValueError) as exc:
            self.failure_detail["capture_error"]=type(exc).__name__

    def inspect_startup(self, canvas, planner, frame):
        """Content-free evidence about our own window and worker only."""
        import os
        status={"worker_state":getattr(planner,"state","unknown"),
                "worker_bound":self.worker is not None and getattr(planner,"proc",None) is self.worker,
                "frame_verified":bool(frame), "canvas_focused":bool(getattr(canvas,"focused",False))}
        try:
            from AppKit import NSWorkspace
            front=NSWorkspace.sharedWorkspace().frontmostApplication()
            window=canvas.window._window._nswindow
            status.update(frontmost_owned=front is not None and int(front.processIdentifier())==os.getpid(),
                          key_window=bool(window.isKeyWindow()), visible=bool(window.isVisible()),
                          miniaturized=bool(window.isMiniaturized()))
        except (ImportError, AttributeError, RuntimeError, TypeError, ValueError):
            status["native_window_status"]="unavailable"
        return status

    def finish(self, canvas, failure=None):
        self.failure = failure
        self.done = True
        canvas.stop("Public smoke finished. Disposable board retained.")
        canvas.quit_interaction = True
        build = canvas.build_identity.receipt()
        report = {"scope":"native public structural smoke; synthetic speech, no physical mic",
                  "build_id":canvas.build_identity.build_id,
                  "source_sha256":build.get("source_sha256"), "git_commit":build.get("git_commit"),
                  "model_expected_sha256":build.get("model_expected_sha256"),
                  "artifact_inventory_sha256":build.get("artifact_inventory_sha256"),
                  "worker_lock_sha256":build.get("worker_lock_sha256"),
                  "renderer_lock_sha256":build.get("renderer_lock_sha256"),
                  "requested_size":str(canvas.window.size), "worker_pid":getattr(self.worker,"pid",None),
                  "startup_status":self.startup_status,
                  "failure_detail":self.failure_detail,
                  "failed_public_replies":[r for r in self.public_replies
                      if failure and r["channel"]==self.channel and r["step"]==self.index+1],
                  "failure":failure, "records":self.records, "images":self.images,
                  "visual_review":"pending", "smoke_passed":failure is None and self.channel == 2,
                  "worker_cleanup_verified":False, "complete":False}
        (self.evidence_dir / "report.json").write_text(json.dumps(report, indent=2))

    def abort(self, error_type):
        """Preserve partial evidence if the app or adapter raises unexpectedly."""
        path = self.evidence_dir / "report.json"
        if path.exists():
            report=json.loads(path.read_text())
            report["failure"]=report.get("failure") or "adapter-error:" + error_type
            report["smoke_passed"]=report["complete"]=False
        else:
            report = {"scope":"native public structural smoke; synthetic speech, no physical mic",
                      "failure":"adapter-error:" + error_type, "records":self.records,
                      "images":self.images, "visual_review":"pending", "smoke_passed":False,
                      "worker_cleanup_verified":False, "complete":False}
        path.write_text(json.dumps(report, indent=2))

    def _quarantine_worker(self, worker):
        """Keep the stock reaper/watchdog alive until its exact child is reaped."""
        if self.planner is not None:
            try:
                self.planner.close()  # request stock-owned retirement only
            except BaseException:
                pass  # even interrupted retirement may not orphan the worker
        # No Popen poll/wait/terminate/kill: racing the stock reaper could
        # signal a reused PID. A parent timeout leaves its durable claim intact.
        while True:
            try:
                if type(worker.returncode) is int:return
                time.sleep(.10)
            except BaseException:
                continue  # never orphan the owned child during teardown

    def confirm_cleanup(self):
        path = self.evidence_dir / "report.json"
        # Fence every future planner bind and Popen before observing worker.
        # If a Popen is in flight, wait for its exact registration under lock.
        # KeyboardInterrupt while waiting cannot safely unwind the process.
        # Latch failure while continuing to establish the cleanup fence.
        interrupted=False
        while True:
            try:
                with self._worker_lock:
                    self._worker_closing=True
                    worker=self.worker
                break
            except BaseException:
                interrupted=True
                continue
        if interrupted:
            self.failure=self.failure or "worker-cleanup-interrupted"
        watch={}
        clean=False
        try:
            deadline=time.monotonic()+CLEANUP_GRACE
            while worker is not None:
                clean=type(worker.returncode) is int  # passive stock receipt only
                if self.planner is not None:
                    try: watch=self.planner.memory_receipt
                    except (AttributeError,RuntimeError,TypeError,ValueError): watch={}
                if type(watch) is not dict:watch={}
                if clean and (self.planner is None or watch.get("finished") is True):
                    break
                if time.monotonic()>=deadline: break
                time.sleep(.05)
            supervised=_cleanup_watchdog_ok(watch,self.baseline.get("physical_bytes"))
            if not path.exists():
                return False
            report = json.loads(path.read_text())
            if interrupted:
                report["failure"]=report["failure"] or "worker-cleanup-interrupted"
            if worker is not None and not clean:
                report["failure"] = report["failure"] or "worker-cleanup-timeout"
            report["memory_watchdog"] = watch
            report["worker_cleanup_verified"] = clean and supervised
            if report["smoke_passed"] is True and not report["worker_cleanup_verified"]:
                report["failure"] = report["failure"] or "watchdog-unverified"
            report["complete"] = bool(report["smoke_passed"] is True and clean and supervised and report["failure"] is None)
            self.failure=report["failure"]
            path.write_text(json.dumps(report, indent=2))
            return report["complete"]
        finally:
            # Missing/malformed evidence must not tear down the only owner of
            # an unresolved worker. The failed receipt above is never upgraded
            # to success even if the stock reaper later completes.
            if worker is not None and type(worker.returncode) is not int:
                self._quarantine_worker(worker)

    def capture(self, canvas, frame, name):
        from PIL import Image
        path = self.evidence_dir / (name + ".png")
        img = read_front_frame(canvas, frame)
        if tuple(img.size) != tuple(frame.drawable[-2:]) or not any(lo != hi for lo,hi in img.getextrema()):
            raise ValueError("Invalid or uniform app framebuffer")
        img.save(path, format="PNG")
        with Image.open(path) as check:
            if check.format != "PNG" or check.size != img.size:
                raise ValueError("Invalid saved framebuffer")
            check.verify()
        self.images.append({"file":path.name, "sha256":sha256(path.read_bytes()).hexdigest(),
                            "size":list(img.size), "frame":frame.sequence})

    def _stable_ids(self, board):
        current = {("node", n["label"]):i for i,n in board.nodes.items()}
        current.update({("edge", e["from"], e["to"]):i for i,e in board.edges.items()})
        ids=set(current.values())
        if (len(ids)!=len(current) or ids & (self.seen_ids-self.live_ids)
                or any(k in self.identities and self.identities[k] != v for k,v in current.items())):
            return False
        self.seen_ids.update(ids)
        self.live_ids=ids
        self.identities = current
        return True

    def tick(self, canvas):
        from drawvoice.endpoint_canvas import observe_frame
        if self.done:
            return
        now = time.monotonic()
        planner = canvas.endpoint_dispatch.planner
        if self.planner is None and planner is not None:
            self.bind_planner(planner)
        if now - self.last_memory_check >= 2:
            try:
                sample = self.memory_probe()
                if (sample["pressure_level"] != 1 or sample["host_headroom_proxy_bytes"] < DESKTOP_RESERVE
                        or sample["swap_used_bytes"] > self.baseline["swap_used_bytes"]):
                    return self.finish(canvas, "memory-guard")
            except (RuntimeError, KeyError):
                return self.finish(canvas, "memory-unverified")
            self.last_memory_check = now
        frame = observe_frame(canvas)
        if self.step_started is None:
            if planner is None:
                return self.finish(canvas, "worker-unprovisioned")
            if planner.ready and self.worker_ready_at is None:
                self.worker_ready_at=now
            if self.worker_ready_at is not None and not frame:
                if now-self.last_startup_sample>=2:
                    self.startup_status=self.inspect_startup(canvas,planner,frame)
                    self.last_startup_sample=now
                if now-self.worker_ready_at>45:
                    return self.finish(canvas,"startup-focused-frame-unverified")
            if now - self.started > 200:
                return self.finish(canvas, "startup-timeout")
            if not frame or not planner.ready or planner.pid is None:
                return
            if self.worker is None or planner.proc is not self.worker:
                return self.finish(canvas, "worker-identity")
            self.step_started = now
            self.owner_frame = frame
        elif not frame or not self.owner_frame.same_owned_focus(frame):
            return self.finish(canvas, "focus-or-frame-lost")
        if planner is None or planner.proc is not self.worker or planner.pid is None:
            return self.finish(canvas, "worker-identity")
        if now - self.step_started > 12:
            self.record_failure_detail(canvas,planner,frame,"timeout")
            return self.finish(canvas, "step-timeout")
        if self.last_frame is not None and frame.sequence <= self.last_frame.sequence:
            return  # Never reuse an old swapped frame as new evidence.
        self.last_frame = frame
        ctl = canvas.controller
        graph_now=ctl.board.snapshot()
        if (ctl.board.revision == self.last_revision and
                (graph_now["nodes"],graph_now["edges"]) != self.previous_graph):
            return self.finish(canvas, "silent-board-mutation")
        if self.issued and ctl.board.revision > self.last_revision + 1:
            return self.finish(canvas, "unexpected-extra-edit")
        if not self.issued and ctl.board.revision != self.last_revision:
            return self.finish(canvas, "unexpected-board-change")
        if self.index == len(STEPS):
            if ctl.board.nodes or ctl.board.edges:
                return self.finish(canvas, "nonempty-board-after-undo")
            self.channel += 1
            self.index = 0
            self.issued = self.approved = False
            self.step_started = now
            if self.channel == 2:
                return self.finish(canvas)
            canvas.stop("Switching to synthetic speech input.")
            canvas.toggle_mic()
            return

        action, text, nodes, edges = STEPS[self.index]
        if not self.issued:
            if action == "undo":
                if not click_control(canvas, "undo"):
                    return self.finish(canvas, "undo-control-missing")
            elif self.channel == 0:
                canvas.paste_text(text)
                canvas.submit()
            else:
                self.voice_turn += 1
                self.voice.final(self.voice_turn, text)
            self.issued = True
            self.issued_frame = frame
            return

        proposal = ctl.reviewable_proposal()
        if proposal is not None:
            if (action != "link" or self.approved or not exact_link_preview(ctl.board, proposal)
                    or canvas.shown_proposal is not proposal or ctl._presented_proposal is not proposal
                    or frame.sequence <= self.issued_frame.sequence):
                return self.finish(canvas, "unexpected-or-unverified-preview")
            try:
                self.capture(canvas, frame, f"c{self.channel}-s{self.index}-preview")
            except (OSError, ValueError):
                return self.finish(canvas, "frame-capture")
            self.preview = {"document":json.loads(proposal.document), "rows":list(proposal.rows),
                            "frame":frame.sequence, "approved":False}
            self.preview_frame = frame
            if not click_control(canvas, "approve"):
                return self.finish(canvas, "approve-control-missing")
            self.preview["approved"] = True
            self.approved = True
            return

        if ctl.board.revision == self.last_revision + 1:
            if not graph_matches(ctl.board, nodes, edges) or not self._stable_ids(ctl.board):
                return self.finish(canvas, "wrong-graph-or-identity")
            if action != "undo":
                diag = ctl.last_diagnostic
                if (getattr(diag,"reason",None) != "frame-acknowledged"
                        or getattr(diag,"attempt",None) != 1
                        or getattr(diag,"input_channel",None) != ("typed","voice")[self.channel]):
                    return self.finish(canvas, "missing-first-attempt-frame-receipt")
            if action == "link":
                if not self.approved or not self.preview:
                    return self.finish(canvas, "link-without-approval")
                expected = self.preview["document"]["ops"][0]
                actual = ctl.board.edges.get(expected["id"], {})
                if any(actual.get(k) != expected[k] for k in ("from","to","heads","label")):
                    return self.finish(canvas, "wrong-arrow-identity")
            if frame.sequence <= self.issued_frame.sequence or (action == "link" and
                    (not self.approved or frame.sequence <= self.preview_frame.sequence)):
                return self.finish(canvas, "stale-frame")
            graph = ctl.board.snapshot()
            if action != "undo" and any(
                    graph[group].get(ident) != row for group, prior in
                    zip(("nodes","edges"), self.previous_graph) for ident,row in prior.items()):
                return self.finish(canvas, "untouched-object-changed")
            if action == "undo":
                if not self.history or (graph["nodes"],graph["edges"]) != self.history.pop():
                    return self.finish(canvas, "undo-not-exact")
            else:
                # The previous acknowledged graph is the only allowed Undo target.
                self.history.append(self.previous_graph)
            try:
                self.capture(canvas, frame, f"c{self.channel}-s{self.index}-frame")
            except (OSError, ValueError):
                return self.finish(canvas, "frame-capture")
            diag = ctl.last_diagnostic
            self.records.append({"channel":("typed","injected_final")[self.channel],
                                 "step":self.index+1, "text":text, "action":action,
                                 "revision":ctl.board.revision, "frame":frame.sequence,
                                 "attempt":getattr(diag,"attempt",None),
                                 "outcome":getattr(diag,"reason",None),
                                 "preview":self.preview, "graph":graph})
            self.last_revision = ctl.board.revision
            self.previous_graph = (graph["nodes"],graph["edges"])
            self.preview = self.preview_frame = None
            self.index += 1
            self.issued = self.approved = False
            self.step_started = now
            return
        if ctl.last_diagnostic and ctl.last_diagnostic.reason in (
                "worker-not-ready","worker-unavailable","frame-failed","frame-expired",
                "frame-stale","invalid-plan","layout-fit","reference-conflict","abstain","clarify",
                "proposal-unwitnessed","copy-literal-label-case","worker-revoked","worker-stale",
                "deadline","request-invalid","input-expired","validation-error","board-constraint",
                "invalid-json","invalid-envelope","stale-turn","unsupported-transaction"):
            if ctl.model_request is None and not ctl.staged and proposal is None:
                self.record_failure_detail(canvas,planner,frame,"rejected")
                return self.finish(canvas, "model-or-presentation:" + ctl.last_diagnostic.reason)
