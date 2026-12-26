"""Run completion-first M2 correction checks against the hidden native window.

Synthetic events only. Does not open a microphone, inspect the desktop, use the
system clipboard, call a model, or save a private user's board.
"""
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.viewport import to_scene
from native_m1_controls import Synthetic


def main():
    from pyglet.window import mouse
    steps = []
    def trial(c):
        ctl = c.controller
        i = len(steps)

        def command(text):
            c.paste_text(text); c.submit()

        def click(p):
            pt = to_scene(p)
            c.on_mouse_press(pt, mouse.LEFT, 0)
            c.on_mouse_release(pt, mouse.LEFT, 0)

        if i == 0:
            command("draw a box labeled RAM then add a box labeled CPU then add a box labeled RAM")
            steps.append("seed board")
        elif i == 1:
            assert ctl.board.revision == 1
            command("connect RAM to CPU")
            assert ctl.choice_ids == ("n1","n3") and not ctl.staged
            steps.append("ambiguous command has not published")
        elif i == 2:
            badges = dict(c.view.badges(c.layout, ctl.choice_ids))
            assert len(c.selection) and len(badges) == 2
            click(badges["n3"])
            assert not ctl.board.edges and ctl.staged
            steps.append("picked the second visible choice")
        elif i == 3:
            assert ctl.board.edges["e1"]["from"] == "n3" and ctl.board.edges["e1"]["to"] == "n2"
            click(c.view.to_design(c.layout,c.layout.nodes["n1"].center))
            assert ctl.selected == "n1"
            command("rename it to Old Memory")
            steps.append("clicked and corrected the first RAM")
        elif i == 4:
            assert ctl.board.nodes["n1"]["label"] == "Old Memory"
            command("delete CPU")
            assert not ctl.staged and "1 incident" in ctl.status
            steps.append("deletion disclosed affected edge")
        elif i == 5:
            assert ctl.board.revision == 3
            command("confirm delete")
            steps.append("confirmed specific delete")
        elif i == 6:
            assert not ctl.board.edges and "n2" not in ctl.board.nodes
            command("undo")
            steps.append("undo")
        elif i == 7:
            assert ctl.board.nodes["n2"]["label"] == "CPU" and ctl.board.edges["e1"]["from"] == "n3"
            command("clear board")
            assert not ctl.staged and ctl.clear_request
            steps.append("clear requires confirmation even when typed")
        elif i == 8:
            command("color CPU gold")
            steps.append("another command disarms clear")
        elif i == 9:
            command("confirm clear")
            assert not ctl.staged and len(ctl.board.nodes) == 3
            assert ctl.board.edges["e1"]["from"] == "n3" and ctl.board.revision == 6
            steps.append("stale clear did not change displayed diagram")
            c.quit_interaction = True
    start = time.monotonic()
    run_app(options(["--baseline","--size","800x450"]),voice=Synthetic(),after_frame=trial,hidden=True)
    assert len(steps) == 10
    print(json.dumps(dict(checks=steps, passed=True, physical_microphone=False,
                          seconds=round(time.monotonic()-start,3))))


if __name__ == "__main__":
    main()
