"""M2.4 hidden Mac test: real native windows; synthetic picker and no capture devices.

Run .venv/bin/python -B tests/native_m2_files.py. No user file/dialog/clipboard.
The second window is in a new process. Children are private test harness modes.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from drawvoice.app import options, run_app
from drawvoice.persistence import load_board
from drawvoice.viewport import to_scene


class NoMic:
    def start(self): raise AssertionError("The file workflow must never open the mic.")
    def stop(self): pass
    def poll(self): return []


def canvas_hash(canvas):
    image = canvas.get_image().convert("RGB")
    w,h = image.size
    ink = image.crop((round(26*w/1280),round(80*h/720),round(1254*w/1280),round(590*h/720)))
    assert len(ink.getcolors(ink.width*ink.height)) > 20, "Blank/flat diagram."
    return hashlib.sha256(ink.tobytes()).hexdigest()


def run_phase(mode, folder):
    phases = []
    path, expected = folder / "rehearsal.drawvoice.json", folder / "expected.json"
    def check(c):
        from pyglet.window import key, mouse
        import AppKit
        b = c.controller.board
        def press(symbol, mod=0):
            w = c.window._window
            w.dispatch_event("on_key_press",symbol,mod)
            w.dispatch_pending_events()
        def type_command(cmd):
            w = c.window._window
            w.dispatch_event("on_text",cmd)
            w.dispatch_pending_events()
            press(key.ENTER)
            assert c.controller.staged, (cmd,c.controller.status)
        def dialog(symbol, dest=None, response=None, confirm=None):
            # Substitute picker/alert classes for this single key. No system panels open.
            panel, alert = MagicMock(), MagicMock()
            parent, warning = MagicMock(), MagicMock()
            parent.openPanel.return_value = parent.savePanel.return_value = panel
            warning.alloc.return_value.init.return_value = alert
            panel.runModal.return_value = AppKit.NSModalResponseOK if response is None else response
            panel.URL.return_value.path.return_value = str(dest if dest else path)
            alert.runModal.return_value = confirm
            with patch.multiple(AppKit, NSSavePanel=parent, NSOpenPanel=parent, NSAlert=warning):
                press(symbol, key.MOD_COMMAND)
            return panel.runModal.call_count, alert.runModal.call_count
        i = len(phases)
        assert not c.capture
        if mode == "open":
            if i == 0:
                assert not b.nodes
                assert dialog(key.O) == (1,0)
                assert c.controller.staged and not b.nodes and c.saved_revision == 0
                phases.append("new process stages a saved diagram without prepublishing")
            elif i == 1:
                published = load_board(path)
                assert b.history == b.redo_history == []
                assert b.revision == c.saved_revision == 1
                assert list(b.nodes.items()) == list(published.nodes.items())
                assert list(b.edges.items()) == list(published.edges.items())
                assert b.next_ids == published.next_ids
                assert dialog(key.E, folder / "reopened.svg") == (1,0)
                assert (folder / "first.svg").read_bytes() == (folder / "reopened.svg").read_bytes()
                assert canvas_hash(c) == json.loads(expected.read_text())["canvas"]
                phases.append("fresh process displays identical pixels/ordered graph/anchors and exports identical SVG")
                c.quit_interaction = True
            return
        if i == 0:
            type_command("Draw a box labeled RAM.")
            assert dialog(key.S) == dialog(key.E) == (0,0)
            assert not path.exists() and not b.nodes
            phases.append("pending typed edit blocks Save and Export before presentation")
        elif i == 1:
            type_command("Draw a box labeled CPU.")
            phases.append("nodes created by normal typed commands")
        elif i == 2:
            type_command("Connect RAM to CPU.")
            phases.append("typed connector accepted")
        elif i == 3:
            assert b.revision == 3 and "e1" in b.edges
            start = to_scene(c.view.from_logical(c.layout,(1,0)))
            end = to_scene(c.view.from_logical(c.layout,(1.375,.5625)))
            delta = tuple(y-x for x,y in zip(start,end))
            c.on_mouse_press(start,mouse.LEFT,0)
            c.on_mouse_drag(end,delta,mouse.LEFT,0)
            assert c.gesture and c.gesture[0] == "drag"
            assert dialog(key.S) == dialog(key.E) == (0,0)
            assert c.gesture and not path.exists()
            c.on_mouse_release(end,mouse.LEFT,0)
            assert c.controller.staged and b.nodes["n2"]["x"] == 1
            phases.append("Save/Export cannot cancel or serialize an unacknowledged drag")
        elif i == 4:
            assert b.nodes["n2"]["x"] == 1.375 and b.nodes["n2"]["y"] == .5625
            assert (b.edges["e1"]["from"], b.edges["e1"]["to"]) == ("n1","n2")
            c.controller.select(None)
            assert dialog(key.S, response=AppKit.NSModalResponseCancel) == (1,0)
            assert not path.exists()
            assert dialog(key.S) == (1,0) and b.revision == c.saved_revision
            assert dialog(key.E, folder / "first.svg") == (1,0)
            phases.append("explicit save/export only; fractional drag retains live connector identity")
        elif i == 5:
            expected.write_text(json.dumps({"canvas":canvas_hash(c)}))
            type_command("Draw a box labeled Extra.")
            phases.append("new unsaved edit")
        elif i == 6:
            assert b.revision != c.saved_revision and "n3" in b.nodes
            for cancelled in (AppKit.NSAlertFirstButtonReturn, AppKit.NSModalResponseAbort):
                assert dialog(key.O, confirm=cancelled) == (1,1)
                assert not c.controller.staged and "n3" in b.nodes
            broken = folder / "invalid.drawvoice.json"
            broken.write_text('{"version":0}')
            assert dialog(key.O, broken, confirm=AppKit.NSAlertSecondButtonReturn) == (1,1)
            assert not c.controller.staged and "n3" in b.nodes and b.revision != c.saved_revision
            assert dialog(key.O, confirm=AppKit.NSAlertSecondButtonReturn) == (1,1)
            assert c.controller.staged and "n3" in b.nodes
            original_update = c.update_frame
            def failing_presentation(*args,**kwargs):
                c.update_frame = original_update
                raise RuntimeError("Injected first frame failure")
            c.update_frame = failing_presentation
            phases.append("dirty board protected on Cancel/abort/bad file; Replace staged for frame")
        elif i == 7:
            assert "n3" in b.nodes and b.revision != c.saved_revision and not c.controller.staged
            assert dialog(key.O, confirm=AppKit.NSAlertSecondButtonReturn) == (1,1)
            phases.append("failed native frame left old scene dirty; explicit replacement retried")
        elif i == 8:
            assert "n3" not in b.nodes and list(b.nodes) == ["n1","n2"]
            assert b.history == b.redo_history == [] and b.revision == c.saved_revision
            phases.append("successful frame publishes replacement, then resets edit scope")
            c.quit_interaction = True
    run_app(options(["--baseline","--size","800x450"]),voice=NoMic(),after_frame=check,hidden=True)
    assert len(phases) == (2 if mode == "open" else 9)
    print(json.dumps({"phase":mode, "checks":phases}))


def main():
    if len(sys.argv) == 3 and sys.argv[1] in ("create","open"):
        run_phase(sys.argv[1], Path(sys.argv[2]))
        return
    with tempfile.TemporaryDirectory(prefix="drawvoice-persistence-test-") as tmp:
        for mode in ("create","open"):
            subprocess.run([sys.executable, "-B", __file__, mode, tmp], cwd=REPO, timeout=150, check=True)
        rehearsal = Path(tmp)
        print(json.dumps({"passed":True, "fresh_process_restart":True,
            "canvas_crop_sha256": json.loads((rehearsal/"expected.json").read_text())["canvas"],
            "svg_sha256": hashlib.sha256((rehearsal/"first.svg").read_bytes()).hexdigest(),
            "graph_sha256": hashlib.sha256((rehearsal/"rehearsal.drawvoice.json").read_bytes()).hexdigest(),
            "microphone":False,"real_file_picker":False}, sort_keys=True))


if __name__ == "__main__":
    main()
