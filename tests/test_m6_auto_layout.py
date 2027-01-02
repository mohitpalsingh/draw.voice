"""Actual Board/geometry placement contracts; no model, renderer, or mic."""
import copy
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from drawvoice.auto_layout import default_position
from drawvoice.board import Board, LayoutRejected, Rejected
from drawvoice.export import svg
from drawvoice.geometry import FRAME, Drawing, Edge, build_geometry, arrow_tip
from drawvoice.viewport import Viewport
from drawvoice.orthogonal_routes import RouteBudgetExceeded

PUBLIC = Path(__file__).parent / "m6_support" / "public"


def add(board, ident, value, **kwargs):
    board.apply({"revision": board.revision, "ops": [
        dict(op="add", id=ident, kind="box", label=value, **kwargs)]})


def check_visible(board):
    """Real geometry and both SVG viewport dimensions; no screenshot claim."""
    layout = build_geometry(board)
    if layout.scale < .87:
        raise AssertionError("Unreadable scale")
    lo, top, hi, bottom = FRAME
    for node in layout.nodes.values():
        left, y = layout.pt((node.outer.x0, node.outer.y0))
        right, z = layout.pt((node.outer.x1, node.outer.y1))
        assert lo <= left <= right <= hi and top <= y <= z <= bottom
    for e in layout.edges.values():
        for tip in (arrow_tip(e.path[-1], e.path[-2]),):
            for p in tip:
                x,y = layout.pt(p)
                assert lo <= x <= hi and top <= y <= bottom
    for w,h in ((800,450),(1280,720)):
        root = ET.fromstring(svg(board,w,h))
        assert root.get("width") == str(w) and root.get("height") == str(h)
        assert root.get("viewBox") == "0 0 1280 720"
    return layout


def replay(design, variant, *, edges):
    """Replay frozen genuine operations one at a time; report earliest failure.

    No model is involved. Captions preserve both relation class and source fact;
    ids/coordinates are not read from external expected drawings. The goal is to
    determine whether the geometry/renderer can present a correct graph at all.
    """
    board = Board()
    by_ref = {item['id']:item for g in ('nodes','edges') for item in design[g]}
    names = {}
    total = 0
    for i, turn in enumerate(design['scripts'][variant],1):
        ref = by_ref[turn['ref']]
        if turn['op'] == 'node':
            ident = f"n{len(board.nodes)+1}"
            names[ref["id"]] = ident
            op = {"op":"add", "id":ident, "kind":ref["kind"],
                   "label":ref["label"], "instances":ref["instances"]}
        elif edges:
            ident=f"e{len(board.edges)+1}"
            op={"op":"connect","id":ident,"from":names[ref["from"]],
                "to":names[ref["to"]],"heads":"end",
                "label":"Arrow" if not board.edges else f"Arrow {len(board.edges)}",
                "caption":f'{ref["relation"]}: {ref["caption"]}'}
        else:
            continue
        previous = board.snapshot()
        try:
            candidate=board.stage({"revision":board.revision,"ops":[op]})
            check_visible(candidate)
            board.ack(candidate)
        except (Rejected, AssertionError) as exc:
            assert board.snapshot() == previous
            return total, (i, turn['op'], turn['ref'], str(exc))
        total += 1
        # A default placement cannot move or rename previous nodes.
        for k,v in previous["nodes"].items():
            assert board.nodes[k] == v
    assert len(board.nodes) == len(design["nodes"])
    if edges:
        assert len(board.edges) == len(design["edges"])
        for actual, turn in zip(board.edges.values(),
                                (t for t in design["scripts"][variant] if t["op"]=="edge")):
            e=by_ref[turn["ref"]]
            assert actual["from"] == names[e["from"]] and actual["to"] == names[e["to"]]
            assert actual["caption"] == f'{e["relation"]}: {e["caption"]}'
    return total, None


class Placement(unittest.TestCase):
    def test_right_first_then_wrap_full_fifteen_node_drawing(self):
        board=Board()
        for i in range(15):
            before=copy.deepcopy(board.nodes)
            add(board,f"n{i+1}",f"Service {i+1}")
            self.assertEqual(before,{k:board.nodes[k] for k in before})
            check_visible(board)
        self.assertEqual([(board.nodes[f"n{i+1}"]["x"],board.nodes[f"n{i+1}"]["y"])
                          for i in range(15)],
                         [(i%6,-(i//6)) for i in range(15)])
        prior=board.snapshot()
        self.assertTrue(board.undo())
        self.assertEqual(len(board.nodes),14)
        self.assertTrue(board.redo())
        self.assertEqual(board.nodes,prior['nodes'])

    def test_explicit_caption_reserves_middle_corridor_without_moving_existing_nodes(self):
        board=Board()
        for i in range(4):add(board,f"n{i+1}",f"Service {i+1}")
        board.apply({"revision":board.revision,"ops":[dict(op="connect",id="e1",**{"from":"n1","to":"n2"},label="Arrow",caption="call: request")]})
        before=copy.deepcopy(board.nodes)
        add(board,"n5","Service 5")
        self.assertEqual({k:board.nodes[k] for k in before},before)
        self.assertEqual((board.nodes['n5']['x'],board.nodes['n5']['y']),(3,-2.5))
        check_visible(board)

    def test_explicit_anchor_and_direction_do_not_wrap_or_move_previous_nodes(self):
        board=Board()
        add(board,"n1","API")
        add(board,"n2","DB",anchor="n1",direction="left")
        add(board,"n3","Replica",anchor="n2",direction="down")
        self.assertEqual([(x["x"],x["y"]) for x in board.nodes.values()],
                         [(0,0),(-1,0),(-1,-1)])
        # Explicit right compasses continue to mean right. Do not secretly wrap
        # to rescue an explicit request that violates the board span.
        for i in range(4,9):
            add(board,f"n{i}",f"Region {i}",anchor="n1",direction="right")
        before=board.snapshot()
        with self.assertRaises(Rejected):
            add(board,"n9","Overflow",anchor="n1",direction="right")
        self.assertEqual(board.snapshot(),before)

    def test_dragged_origin_and_explicit_integer_lattice_recovery(self):
        board=Board()
        for i in range(7):
            add(board,f"n{i+1}",f"Service {i+1}")
        board.ack(board.stage_drag("n7",.25,-1))
        before=copy.deepcopy(board.nodes)
        add(board,"n8","Broker")
        self.assertEqual(board.nodes["n8"]["x"],1.25)
        self.assertEqual(board.nodes["n8"]["y"],-1)
        self.assertEqual({k:board.nodes[k] for k in before},before)
        check_visible(board)

    def test_limit_and_failures_leave_inputs_unchanged(self):
        board=Board()
        for i in range(24):
            add(board,f"n{i+1}",f"Node{i+1}")
        before=copy.deepcopy(board)
        with self.assertRaisesRegex(Rejected,"Canvas limit"):
            add(board,"n25","Network")
        self.assertEqual(board,before)
        board.apply({"revision":board.revision,"ops":[dict(op="delete",id="n14")]})
        board.ack(board.stage_drag("n13",.5,-2))
        before=copy.deepcopy(board)
        spec=dict(label="Cache",kind="box",color="blue",instances=1)
        with self.assertRaises(LayoutRejected):
            default_position(board.nodes,board.edges,board.last,"cache",spec)
        self.assertEqual(board,before)
        self.assertEqual(spec,dict(label="Cache",kind="box",color="blue",instances=1))

    def test_all_candidate_probes_share_one_absolute_budget(self):
        board=Board()
        add(board,"n1","API")
        before=copy.deepcopy(board)
        spec=dict(label="Cache",kind="box",color="blue",instances=1)
        with patch("drawvoice.auto_layout.build_geometry",
                   side_effect=[Rejected("First cell blocked"),RouteBudgetExceeded("timeout")]) as geometry:
            with self.assertRaisesRegex(LayoutRejected,"placement budget exhausted"):
                default_position(board.nodes,board.edges,board.last,"cache",spec)
        self.assertEqual(geometry.call_count,2)
        self.assertEqual(geometry.call_args_list[0].kwargs['deadline'],
                         geometry.call_args_list[1].kwargs['deadline'])
        self.assertEqual(board,before)

    def test_crossing_gap_not_pickable_within_hit_slop(self):
        view=Viewport()
        horizontal=Edge(((-80,0),(80,0)),None,"end","blue",((0,0),))
        vertical=Edge(((0,-60),(0,60)),None,"end","blue")
        for scale in (1.,4.):
            layout=Drawing({},{"gapped":horizontal,"continuous":vertical},scale,640,330)
            click=lambda q:view.hit(layout,view.to_design(layout,q))
            self.assertEqual(click((0,0)),"continuous")
            self.assertEqual(click((5,0)),"continuous" if scale == 1. else None)
            self.assertEqual(click((17,0)),"gapped")
            badges=view.badges(layout,["gapped"])
            self.assertEqual(len(badges),1)
            self.assertGreater(abs(view.to_world(layout,badges[0][1])[0]),7)

    def test_every_source_graph_nodes_fit_in_both_frozen_statement_orders(self):
        for p in sorted(PUBLIC.glob("*.json")):
            design=json.loads(p.read_text())
            for variant in design["scripts"]:
                with self.subTest(design=design["id"],variant=variant):
                    self.assertEqual(replay(design,variant,edges=False),
                                     (len(design["nodes"]),None))


@unittest.skipUnless(os.environ.get("DRAWVOICE_TEST_M6_GEOMETRY") == "1",
                     "opt-in full public graph geometry (no model/window)")
class FullPublicGeometry(unittest.TestCase):
    def test_frozen_graphs_with_exact_directed_captions(self):
        for p in sorted(PUBLIC.glob("*.json")):
            design=json.loads(p.read_text())
            for variant in design["scripts"]:
                with self.subTest(design=design["id"],variant=variant):
                    count,first_failure=replay(design,variant,edges=True)
                    print(f"{design['id']} {variant}: {count}/{len(design['scripts'][variant])}; "
                          f"first failure={first_failure}",flush=True)
                    self.assertIsNone(first_failure)
                    self.assertEqual(count,len(design["scripts"][variant]))
