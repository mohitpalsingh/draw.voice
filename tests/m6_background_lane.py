"""Public injected structural replay in a noninteractive process. Never native/holdout evidence.

Use: .venv/bin/python -I -S -B tests/m6_background_lane.py --profile smoke
No GUI session or app input is needed. One invocation is one fresh attempt; stdout
is a progress stream, not persisted release evidence. No terminal end record means
interrupted. Do not merge or resume partial runs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


KIND = 'public-injected-structural-only'
NON_CREDIT = ('live_model', 'native_window', 'file_dialogs', 'physical_microphone',
              'private_journeys', 'release_credit')
_ALLOWED_DLOPEN = {None, '/System/Library/Frameworks/CoreText.framework/CoreText',
                   '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'}
_BLOCKED_IMPORTS = {'AppKit', 'Quartz', 'CoreGraphics', 'ApplicationServices', 'Foundation',
                    'objc', 'ScreenCaptureKit', 'pyglet', 'manimlib', 'OpenGL', 'pyautogui',
                    'pynput', 'sounddevice'}


def no_interaction(event, args):
    """Tripwires for this trusted replay, not a general-purpose security sandbox."""
    blocked = (event in {'os.fork', 'os.forkpty', 'os.posix_spawn', 'os.exec', 'os.system',
                         'subprocess.Popen', 'pty.spawn', 'socket.connect', 'socket.bind'} or
               (event == 'import' and args[0].partition('.')[0] in _BLOCKED_IMPORTS) or
               (event == 'ctypes.dlopen' and args[0] not in _ALLOWED_DLOPEN))
    if blocked:
        raise RuntimeError('noninteractive lane attempted prohibited capability: ' + event)


def qualified_structural(result, key, variant, channel, size, count, topology=False):
    if type(result) is not dict:
        return False
    s = result.get('score')
    if type(s) is not dict:
        return False
    rows = s.get('turns')
    recovery = result.get('recovery')
    return (result.get('kind') == 'injected-controller-geometry-only'
            and result.get('channel') == channel and result.get('size') == size
            and 'failure' in result and result['failure'] is None
            and s.get('design') == key and s.get('script') == variant
            and s.get('topology_only') is topology
            and type(s.get('scheduled')) is int and s['scheduled'] == count
            and s.get('public_graph_exact') is True and 'first_nonpass' in s and s['first_nonpass'] is None
            and type(s.get('unrun')) is int and s['unrun'] == 0
            and type(rows) is list and len(rows) == count
            and all(type(t) is dict and t.get('turn') == i and type(t['turn']) is int
                    and t.get('status') == 'exact' and t.get('exact') is True and t.get('errors') == [] for i, t in enumerate(rows, 1))
            and type(recovery) is dict and set(recovery) == {'undo','svg','roundtrip'}
            and all(v is True for v in recovery.values()))


def emit(event, **kwargs):
    print(json.dumps(dict(event=event, lane=KIND, **dict.fromkeys(NON_CREDIT, False), **kwargs),
                     sort_keys=True, allow_nan=False), flush=True)


def check_matrix(matrix):
    expected = [(d,v,c,z) for d in ('youtube','uber','vllm','ray','netflix','stripe')
                for v in ('forward','alternate') for c in ('typed','injected_final')
                for z in ((800,450), (1280,720))]
    if matrix != expected:
        raise RuntimeError('invalid public matrix: absent, reordered, duplicate, or extra cell')


def run_plan(plan, profile, runner, fingerprint, report=emit):
    if not plan: raise ValueError('empty plan')
    provenance = fingerprint()
    report('start', planned=len(plan), profile=profile, provenance=provenance)
    passed = attempted = 0
    for d,v,c,z in plan:
        attempted += 1
        try:
            r = runner(d, v, c, z, files=True)
            ok = qualified_structural(r, d['id'], v, c, z, len(d['scripts'][v]),d.get('topology_only',False))
            reason = None if ok else (r.get('failure') or {}).get('phase', 'structural-mismatch')
        except Exception as exc:
            ok = False
            reason = type(exc).__name__ + ': ' + str(exc)[:240]
        passed += int(ok)
        report('cell', design=d['id'], variant=v, channel=c, size=z, passed=ok, reason=reason)
        if not ok: break
    if provenance != fingerprint():
        # Absence of an end record invalidates completion; never pool mixed results.
        raise RuntimeError('source, harness or public fixtures changed during replay')
    report('end', planned=len(plan), passed=passed, failed=attempted-passed, unrun=len(plan)-attempted,
           provenance=provenance)
    return int(passed != len(plan))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument('--profile', required=True, choices=('smoke','matrix','cell'))
    ap.add_argument('--cell', type=int, choices=range(1,49), metavar='1..48')
    a = ap.parse_args()
    if (a.profile == 'cell') != (a.cell is not None):
        ap.error('--cell is required only for profile cell')
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        ap.error('use -I -S -B for explicit noninteractive evidence')
    repo = a.repo.resolve(strict=True)
    # Ignore all ambient test/native opt-ins; neither this command nor its descendants
    # starts an app, opens a panel, or uses the live model.
    for k in list(os.environ):
        if k.startswith(('M6_', 'DRAWVOICE_')):
            del os.environ[k]
    # -B suppresses writes, not stale reads. Import the repository from source.
    sys.pycache_prefix = os.devnull
    sys.addaudithook(no_interaction)
    sys.path[:0] = [str(repo), str(repo/'tests')]
    from m6_support import scoring, replay
    corpus = scoring.load_corpus()  # checks every public fixture against SHA256SUMS
    matrix = scoring.public_matrix(corpus)
    check_matrix(matrix)
    if a.profile == 'smoke':
        d = scoring.youtube_slice(corpus['youtube'])
        plan = [(d, 'forward', 'typed', (800,450))]
    else:
        rows = matrix if a.profile == 'matrix' else [matrix[a.cell-1]]
        plan = [(corpus[k], v, c, z) for k,v,c,z in rows]
    from drawvoice.build_info import _source
    def fingerprint():
        source = _source(repo)[0]
        if len(source) != 64: raise RuntimeError('indeterminate source')
        # Revalidate actual fixture contents, not just the manifest, on both boundaries.
        scoring.load_corpus()
        support = Path(scoring.__file__).parent
        paths = [support/t for t in ('__init__.py','public/SHA256SUMS','launchservices.py','native_matrix.py','native_smoke.py',
                                     'reflow_evidence.py','replay.py','scoring.py')]
        return {'product_source':source, 'test_launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'public_support_sha256':{p.relative_to(support).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                                        for p in paths}}
    return run_plan(plan,a.profile,replay.injected_replay,fingerprint)


if __name__ == '__main__':
    raise SystemExit(main())
