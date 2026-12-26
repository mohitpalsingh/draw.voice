"""Explicit macOS probe: .venv/bin/python -B tests/native_m1_rollback.py

The native window is hidden, uses only fixed typed inputs and its own framebuffer.
One staged edit is deliberately failed before presentation. No microphone, model,
screen capture, file output, user clipboard, or change to system settings.
This is not part of normal unit-test discovery because an Aqua session is required.
"""
import hashlib
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app


class Muted:
    def start(self):
        raise AssertionError("this probe must never open the microphone")

    def stop(self):
        pass

    def poll(self):
        return ()


def main():
    phase = 0
    blank = original = final = None
    start = time.monotonic()

    def observe(canvas):
        nonlocal phase, blank, original, final
        from pyglet.window import key

        if time.monotonic() - start > 30:
            raise TimeoutError(f"Timed out at stage {phase}: {canvas.controller.status}")
        c = canvas.controller

        def typed(command):
            canvas.on_text(command)
            canvas.consume_key(key.ENTER, 0)

        def diagram_hash():
            image = canvas.get_image().convert("RGB")
            # Normalized crop for both Retina and 1x displays. The diagram is
            # between the header and status strip; status is expected to change.
            w, h = image.size
            rect = tuple(round(f * d) for f, d in zip(
                (.012, .108, .988, .818), (w, h, w, h)))
            return hashlib.sha256(image.crop(rect).tobytes()).hexdigest()

        if phase == 0:
            blank = diagram_hash()
            phase = 1
            typed("Draw a box labeled RAM.")
        elif phase == 1 and c.board.revision == 1:
            original = diagram_hash()
            assert original != blank, "RAM did not produce new visible pixels"
            assert [n["label"] for n in c.board.nodes.values()] == ["RAM"]
            update_frame = canvas.update_frame

            def fail_staged_frame_once(*args, **kwargs):
                if c.staged and any(n["label"] == "Unshown" for n in c.staged[1].nodes.values()):
                    canvas.update_frame = update_frame
                    raise RuntimeError("Synthetic frame draw fault.")
                return update_frame(*args, **kwargs)

            canvas.update_frame = fail_staged_frame_once
            phase = 2
            typed("Draw an upward arrow to a box labeled Unshown.")
        elif phase == 2 and "Synthetic frame" in c.status:
            assert c.board.revision == 1 and len(c.board.history) == 1 and not c.board.edges
            assert [n["label"] for n in c.board.nodes.values()] == ["RAM"]
            assert diagram_hash() == original, "failed edit changed visible pixels"
            phase = 3
            typed("Rename Unshown to Ghost.")
        elif phase == 3 and "No object named" in c.status:
            assert c.board.revision == 1 and not c.board.edges
            phase = 4
            typed("Draw a stack of three boxes labeled Workers.")
        elif phase == 4 and c.board.revision == 2:
            assert [n["label"] for n in c.board.nodes.values()] == ["RAM", "Workers"]
            assert c.board.nodes["n2"]["instances"] == 3
            final = diagram_hash()
            assert final != original, "the recovery edit was not visible"
            phase = 5
            canvas.quit_interaction = True

    run_app(options(["--baseline"]), voice=Muted(), after_frame=observe, hidden=True)
    assert phase == 5, "native window ended before the trial completed"
    print(json.dumps({"result":"pass","path":"typed/nativeGL, one injected frame fault",
                      "revisions":[0,1,1,1,2],"blank_rgb_sha256":blank,
                      "retained_rgb_sha256":original,"recovered_rgb_sha256":final,
                      "microphone":False,"model":False,"seconds":round(time.monotonic()-start,3)}))


if __name__ == "__main__":
    main()
