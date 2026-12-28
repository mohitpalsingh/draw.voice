"""Candidate A, an offline source-alignment diagnostic, never a production planner.

The claims simulate what an evidence-emitting model could attach to a plan.
Granting the candidate exact source literals makes this a deliberately favorable
test of literal alignment, not a claim about accurate model-produced spans.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from drawvoice.board import Board
from drawvoice.model_authority import compile_plan

def literal_present(source, value):
    # Keep the evidence exact, with case and whitespace normalization only.
    # A boundary prevents a name from being found inside another word.
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in value.split()) + r"(?!\w)"
    return bool(re.search(pattern, source, flags=re.IGNORECASE))

def compare_claims(text, ops, claims, board):
    """Only checks field value coverage, not semantic role assignment."""
    if len(ops) != len(claims): return False
    labels = {ident: obj["label"] for ident,obj in {**board.nodes,**board.edges}.items()}
    doc = compile_plan(json.dumps({"v":"plan","ops":ops}),board).document
    for statement, op, witnessed in zip(ops,doc["ops"],claims):
        verb,_,args = statement.partition(" ")
        expected=[]
        if verb in ("BOX","STACK"):
            if args != "@": expected=[op["label"]]
            labels[op["id"]]=op["label"]
        elif verb=="CONNECT":
            expected=[labels[op["from"]],labels[op["to"]]]
            if " : " in args: expected.append(op["label"])
            labels[op["id"]]=op["label"]
        elif verb=="RENAME":
            expected=[labels[op["id"]],op["value"]]
            labels[op["id"]]=op["value"]
        else: return False
        if witnessed != expected or not all(literal_present(text,x) for x in expected):
            return False
    return True

def run(fixture):
    rows=[]
    for case in fixture["cases"]:
        b=Board()
        b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"CPU"},{"op":"add","id":"n2","kind":"box","label":"RAM"}]})
        baseline=b.snapshot()
        accepted=compare_claims(case["text"],case["ops"],case["claims"],b)
        assert b.snapshot()==baseline, "diagnostic must never publish"
        rows.append({"id":case["id"],"expected":case["expected"],"observed":"allow" if accepted else "reject",
                     "correct":accepted==(case["expected"]=="allow")})
    return {"kind":"injected source evidence only; no inference, frames, or edits",
            "positive_correct":sum(r["correct"] for r in rows if r["expected"]=="allow"),
            "positive_total":sum(r["expected"]=="allow" for r in rows),
            "negative_correct":sum(r["correct"] for r in rows if r["expected"]=="reject"),
            "negative_total":sum(r["expected"]=="reject" for r in rows),"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--fixture",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    data=a.fixture.read_bytes()
    result=run(json.loads(data))
    result["fixture_sha256"]=hashlib.sha256(data).hexdigest()
    result["candidate_sha256"]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.out.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=2))
