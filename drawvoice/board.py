"""Validated atomic commands. No model-authored code or coordinates."""
from dataclasses import dataclass, field
from copy import deepcopy
import json
import re
from . import label_registry

ID = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
COLORS = {"blue":"#58C4DD", "green":"#83C167", "white":"#EDEFF4", "red":"#FC6255", "gold":"#F0AC5F", "teal":"#5CD0B3", "gray":"#A3A7AD"}
DIRECTIONS = {"right":(1,0), "left":(-1,0), "up":(0,1), "down":(0,-1)}
LIMIT = 24
HISTORY_LIMIT = 40
# Host-space bounds keep drag/drop and persisted coordinates finite and bounded.
# Coordinates are logical grid units, not pixels or viewport-relative fractions.
POSITION_LIMIT = 4096

class Rejected(ValueError):
    pass


class LayoutRejected(Rejected):
    """A valid scratch graph could not satisfy the shared pure layout."""

def require(ok, msg):
    if not ok:
        raise Rejected(msg)

def identifier(s):
    require(type(s) is str and ID.fullmatch(s), "Invalid identifier.")
    return s

def label(s, empty=False):
    require(type(s) is str and len(s)<=80 and (empty or s.strip()) and all(c.isprintable() for c in s), "Invalid label.")
    return s

def fields(row, required, optional=()):
    require(type(row) is dict and set(required)<=row.keys() and row.keys()<=set(required)|set(optional), "Invalid operation fields.")

def color(s):
    require(type(s) is str and s in COLORS, "Unknown color.")
    return s

def decode(raw):
    require(type(raw) is str and len(raw.encode())<=12000, "Response too large.")
    try:
        def unique(pairs):
            out={}
            for k,v in pairs:
                require(k not in out, "Duplicate JSON field.")
                out[k]=v
            return out
        doc=json.loads(raw,object_pairs_hook=unique)
    except (json.JSONDecodeError,RecursionError) as exc:
        raise Rejected("Model did not return a valid JSON command.") from exc
    require(type(doc) is dict, "Expected a command object.")
    return doc

def check_placement(nodes, edges):
    """Shared final-transaction checks for both commands and direct manipulation."""
    for edge in edges.values():
        if edge["direction"] != "auto":
            src, dst = nodes[edge["from"]], nodes[edge["to"]]
            dx, dy = DIRECTIONS[edge["direction"]]
            require((dst["x"]-src["x"])*dx + (dst["y"]-src["y"])*dy > 0,
                    "Move conflicts with an existing arrow direction. Remove or reposition the arrow first.")
    if nodes:
        xs = [n["x"] for n in nodes.values()]
        ys = [n["y"] for n in nodes.values()]
        require(all(-POSITION_LIMIT <= v <= POSITION_LIMIT for v in xs+ys),
                "Position exceeds the board bounds.")
        require(max(xs)-min(xs) <= 6 and max(ys)-min(ys) <= 5, "Canvas is full in that direction.")


@dataclass
class Board:
    nodes: dict = field(default_factory=dict)
    edges: dict = field(default_factory=dict)
    revision: int = 0
    last: str | None = None
    history: list = field(default_factory=list,repr=False)

    # Only the allocator is monotonic across Undo. Restoring the old content
    # must not make an ID in a previous recording refer to a different object.
    next_ids: dict = field(default_factory=lambda: {"n":1, "e":1}, repr=False)

    redo_history: list = field(default_factory=list, repr=False)
    next_labels: dict = field(default_factory=label_registry.counters, repr=False)

    def _candidate(self, board):
        board._staged_by = (self, self.revision)
        return board

    def stage(self, doc):
        """Validate an edit on an isolated candidate; no publication or undo side effect."""
        require(isinstance(doc, dict) and doc.get("status") != "clarify",
                "A clarification is not a board edit.")
        candidate = deepcopy(self)
        candidate.apply(doc)
        return self._candidate(candidate)

    def validate_transaction(self, doc):
        """Prove board constraints on scratch; never stage, acknowledge or publish."""
        if not isinstance(doc, dict) or doc.get("status") == "clarify":
            raise Rejected("A clarification is not a board edit.")
        scratch = deepcopy(self)
        scratch.apply(doc)
        from .geometry import build_geometry
        try:
            build_geometry(scratch)
        except Rejected as exc:
            # Same canonical layout as the scene_group renderer, not a second
            # placement algorithm or a native-frame/legibility claim.
            raise LayoutRejected("The proposed drawing cannot fit this board clearly.") from exc

    def stage_undo(self):
        if not self.history:
            return None
        candidate = deepcopy(self)
        candidate.undo()
        return self._candidate(candidate)

    def stage_redo(self):
        if not self.redo_history:
            return None
        candidate = deepcopy(self)
        candidate.redo()
        return self._candidate(candidate)

    def stage_drag(self, node_id, x, y):
        """One pointer release stages one move. Motion/preview never enters history.

        Only the trusted pointer path supplies coordinates, in logical grid units.
        Command documents cannot specify position or issue a drag operation.
        """
        require(identifier(node_id) in self.nodes, "Drag an existing node.")
        require(all(type(v) in (int, float) and -POSITION_LIMIT <= v <= POSITION_LIMIT
                    for v in (x, y)), "Invalid drag position.")
        x, y = round(x, 6), round(y, 6)
        if (x, y) == (self.nodes[node_id]["x"], self.nodes[node_id]["y"]):
            return None
        candidate = deepcopy(self)
        before = candidate.snapshot()
        candidate.nodes[node_id].update(x=x, y=y)
        check_placement(candidate.nodes, candidate.edges)
        # Use the same actual shape sizes and routing as both presentations;
        # do not guess an overlap from a grid cell, especially on fractional drops.
        from .geometry import build_geometry
        build_geometry(candidate)
        candidate._record_edit(before)
        return self._candidate(candidate)

    def stage_label_normalization(self):
        """Explicit legacy migration, one reversible graph edit; never invoked on load."""
        candidate = deepcopy(self)
        values = label_registry.seeded(self)
        occupied = {label_registry.key(o["label"]) for o in (*self.nodes.values(), *self.edges.values()) if o["label"].strip()}
        seen = set()
        changes = []
        for group, objects in (("node", candidate.nodes), ("edge", candidate.edges)):
            for ident, obj in objects.items():
                old = obj["label"]
                normalized = label_registry.key(old)
                if not normalized or normalized in seen:
                    kind = ("Arrow" if group == "edge" else "Stack" if obj["instances"] > 1
                            else obj["kind"].title())
                    try: new = label_registry.allocate(values, occupied, kind)
                    except ValueError as exc: raise Rejected(str(exc)) from exc
                    obj["label"] = new
                    occupied.add(label_registry.key(new))
                    changes.append((ident, old, new))
                seen.add(label_registry.key(obj["label"]))
        if not changes:
            return None, ()
        candidate.next_labels = values
        from .geometry import build_geometry
        build_geometry(candidate)
        candidate._record_edit(self.snapshot())
        return self._candidate(candidate), tuple(changes)

    def stage_open(self, loaded):
        """Stage a decoded, validated document without importing its session state.

        The loader owns file/schema validation. Opening establishes a new history
        and ID scope, but still increments the current presentation epoch.
        """
        require(isinstance(loaded, Board), "Expected a validated drawing document.")
        candidate = Board(nodes=deepcopy(loaded.nodes), edges=deepcopy(loaded.edges),
                          last=loaded.last, next_ids=dict(loaded.next_ids),
                          next_labels=label_registry.seeded(loaded),
                          revision=self.revision+1)
        check_placement(candidate.nodes, candidate.edges)
        return self._candidate(candidate)

    def ack(self, candidate):
        """Publish only the candidate which just became visible, once."""
        origin, revision = getattr(candidate, "_staged_by", (None,None))
        require(origin is self and revision == self.revision and
                candidate.revision == self.revision+1, "Stale board presentation.")
        # The presenter may retain its candidate. Never let its later mutation
        # alter the acknowledged scene or either history stack by aliasing it.
        self.nodes, self.edges, self.last = deepcopy(candidate.nodes), deepcopy(candidate.edges), candidate.last
        self.history, self.redo_history = deepcopy(candidate.history), deepcopy(candidate.redo_history)
        self.revision, self.next_ids = candidate.revision, dict(candidate.next_ids)
        self.next_labels = dict(candidate.next_labels)
        del candidate._staged_by

    def snapshot(self):
        return {"revision":self.revision,"last":self.last,"nodes":deepcopy(self.nodes),"edges":deepcopy(self.edges)}

    def context(self):
        return {"revision":self.revision,"last":self.last,"next_ids":dict(self.next_ids),
                "nodes":[{"id":k,"label":v["label"],"kind":v["kind"],"instances":v.get("instances",1)} for k,v in self.nodes.items()],
                "edges":[{"id":k,"from":v["from"],"to":v["to"],"label":v["label"],"heads":v["heads"],"direction":v["direction"]} for k,v in self.edges.items()]}

    def _record_edit(self, before):
        self.history.append(before)
        del self.history[:-HISTORY_LIMIT]
        self.redo_history.clear()
        self.revision += 1

    def _travel(self, source, target):
        if not source:
            return False
        target.append(self.snapshot())
        del target[:-HISTORY_LIMIT]
        state = source.pop()
        self.nodes, self.edges, self.last = state["nodes"], state["edges"], state["last"]
        # IDs never rewind, nor does the revision restored from the snapshot.
        self.revision += 1
        return True

    def undo(self):
        return self._travel(self.history, self.redo_history)

    def redo(self):
        return self._travel(self.redo_history, self.history)

    def apply(self, doc):
        require(type(doc) is dict, "Expected JSON object.")
        if doc.get("status")=="clarify":
            fields(doc,["status","message"])
            return label(doc["message"])
        fields(doc,["revision","ops"])
        require(type(doc["revision"]) is int and doc["revision"]==self.revision,"Drawing changed; repeat the command.")
        ops=doc["ops"]
        require(type(ops) is list and 1<=len(ops)<=8,"Expected one to eight drawing operations.")
        before=self.snapshot()
        nodes,edges,last=deepcopy(self.nodes),deepcopy(self.edges),self.last
        next_labels=label_registry.seeded(self)
        def node(i):
            i=identifier(i)
            require(i in nodes,"Unknown object. Name an existing box or circle.")
            return nodes[i]
        def unique(i):
            i=identifier(i)
            require(i not in nodes and i not in edges,"Object ID already exists.")
            return i
        def occupied(x,y,skip=None):
            return any(k!=skip and (v["x"],v["y"])==(x,y) for k,v in nodes.items())
        def location(anchor,direction,skip=None):
            require(type(direction) is str and direction in DIRECTIONS,"Expected left, right, up or down.")
            ref=node(anchor); dx,dy=DIRECTIONS[direction]
            for d in range(1,LIMIT+1):
                x,y=ref["x"]+dx*d,ref["y"]+dy*d
                if not occupied(x,y,skip): return x,y
            raise Rejected("No room in that direction.")
        for op in ops:
            require(type(op) is dict,"Invalid drawing operation.")
            action=op.get("op")
            if action=="add":
                fields(op,["op","id","kind","label"],["anchor","direction","color","instances"])
                i=unique(op["id"]); k=op["kind"]
                require(type(k) is str and k in ("box","circle","text"),"Unknown shape.")
                require(("anchor" in op)==("direction" in op),"Anchor and direction must be paired.")
                anchor=op.get("anchor",last)
                if anchor is not None:
                    x,y=location(anchor,op.get("direction","right"))
                else:
                    x,y=0,0
                instances=op.get("instances",1)
                require(type(instances) is int and 1<=instances<=12 and (k=="box" or instances==1),
                        "Only boxes may be stacked, with one to twelve instances.")
                nodes[i]={"instances":instances,"kind":k,"label":label(op["label"]),"x":x,"y":y,"color":color(op.get("color","blue"))}
                label_registry.observe(next_labels, nodes[i]["label"])
                last=i
            elif action=="connect":
                fields(op,["op","id","from","to"],["label","heads","color","direction"])
                i=unique(op["id"]); a=op["from"]; b=op["to"]
                node(a); node(b)
                require(a!=b,"Self connections are not yet supported.")
                heads=op.get("heads","end")
                require(type(heads) is str and heads in ("none","end","both"),"Invalid arrowheads.")
                direction=op.get("direction","auto")
                require(type(direction) is str and direction in ("auto",*DIRECTIONS),"Invalid arrow direction.")
                # A requested compass direction is a constraint on existing geometry.
                if direction!="auto":
                    dx,dy=DIRECTIONS[direction]
                    require((nodes[b]["x"]-nodes[a]["x"])*dx+(nodes[b]["y"]-nodes[a]["y"])*dy>0,
                            "Arrow direction conflicts with existing placement; move an object first.")
                edges[i]={"from":a,"to":b,"label":label(op.get("label",""),True),"heads":heads,"color":color(op.get("color","white")),"direction":direction}
                label_registry.observe(next_labels, edges[i]["label"])
            elif action in ("label","color","delete"):
                fields(op,["op","id"]+([] if action=="delete" else ["value"]))
                i=identifier(op["id"])
                require(i in nodes or i in edges,"Unknown object or arrow.")
                if action=="delete":
                    if i in nodes:
                        del nodes[i]
                        edges={k:v for k,v in edges.items() if i not in (v["from"],v["to"])}
                        if last==i: last=next(reversed(nodes),None)
                    else: del edges[i]
                else:
                    item=nodes.get(i,edges.get(i))
                    item[action]=label(op["value"],i in edges) if action=="label" else color(op["value"])
                    if action=="label": label_registry.observe(next_labels, item["label"])
            elif action=="move":
                fields(op,["op","id","anchor","direction"])
                i=identifier(op["id"]); obj=node(i)
                require(i!=op["anchor"],"Cannot move relative to itself.")
                obj["x"],obj["y"]=location(op["anchor"],op["direction"],i)
            elif action=="clear":
                fields(op,["op"]); nodes={}; edges={}; last=None
            else:
                raise Rejected("Unsupported drawing operation.")
            require(len(nodes)<=LIMIT and len(edges)<=48,"Canvas limit reached.")
        # Moving one endpoint must not leave an earlier explicit compass
        # constraint pointing the other way. Check the final transaction,
        # not intermediate positions while both endpoints are being moved.
        check_placement(nodes, edges)
        for op in ops:
            if op["op"] not in ("add","connect"): continue
            match=re.fullmatch(r"([ne])([0-9]{1,9})",op["id"])
            if match:
                prefix=match[1]; self.next_ids[prefix]=max(self.next_ids.get(prefix,1),int(match[2])+1)
        self.nodes,self.edges,self.last=nodes,edges,last
        self.next_labels=next_labels
        self._record_edit(before)
        return "Drawn."
