"""plan: turn a request in plain words into a route, a preset, its options, the facts that matter and what to avoid."""
import os
import re

from . import game as gamemod, project
from .core import ROOT, data


def _score(text, words):
    hits, score = [], 0
    for w in words:
        if re.search(r"(?<![a-z0-9])%s(?:s)?(?![a-z0-9])" % re.escape(w.lower()), text):
            hits.append(w)
            score += 2 if (" " in w or "." in w) else 1
    return score, hits


def facts(query=None, game_id=None):
    db = data("facts")
    rows = db["facts"]
    if game_id:
        rows = [f for f in rows if f.get("game") in (None, game_id)]
    if query:
        ws = query.lower().split()
        rows = [f for f in rows if all(w in (f["id"] + " " + f["topic"] + " " + f["fact"]).lower() for w in ws)]
    return {"tiers": db["tiers"], "count": len(rows), "facts": rows}


def plan(request, game_id=None):
    prof = gamemod.profile(game_id)
    routes = data("routes")
    text = request.lower()
    ranked = []
    for r in routes["routes"]:
        score, hits = _score(text, r["words"])
        if score:
            ranked.append((score, r, hits))
    ranked.sort(key=lambda x: (-x[0], -x[1].get("priority", 0)))
    matched = {r["id"]: (r, h) for _, r, h in ranked}
    for rule in routes.get("combine", []):  # two routes that together mean a third
        if all(i in matched for i in rule["when_all"]) and any(i in matched for i in rule["when_any"]):
            target = next(r for r in routes["routes"] if r["id"] == rule["route"])
            hits = sorted({w for i in rule["when_all"] + rule["when_any"] if i in matched for w in matched[i][1]})
            ranked = [(10 ** 6, target, hits)] + [x for x in ranked if x[1]["id"] != target["id"]]
            break
    if not ranked:
        best, hits = next(r for r in routes["routes"] if r["id"] == "free"), []
        confidence = "none: no keyword matched, so this is the free-form route. Name the thing to change (armor, texture, script, NPC, monster, body shape ...) for a sharper plan"
    else:
        _, best, hits = ranked[0]
        confidence = "matched: " + ", ".join(hits)
    fact_rows = {f["id"]: f for f in data("facts")["facts"]}
    out = {"request": request, "game": {"id": prof["id"], "title": prof["title"], "support": prof["support"], "note": prof["support_note"]},
           "route": best["id"], "title": best["title"], "confidence": confidence}
    steps = list(routes["always"]["first"])
    if best.get("preset"):
        p = project.preset(best["preset"])
        out["preset"] = {"id": p["id"], "title": p["title"], "summary": p["summary"], "adult": p.get("adult", False),
                         "options": [{"id": o["id"], "type": o["type"], "default": o["default"], "choices": o.get("choices"),
                                      "help": o["help"]} for o in p.get("options", [])]}
        steps += p.get("steps", [])
        out["avoid"] = p.get("avoid", []) + routes["always"]["avoid"]
        out["tools"] = p.get("tools", [])
    else:
        steps += best.get("commands", [])
        out["avoid"] = routes["always"]["avoid"]
    out["steps"] = steps
    out["facts"] = [{"id": i, "tier": fact_rows[i]["tier"], "fact": fact_rows[i]["fact"]} for i in best.get("facts", []) if i in fact_rows]
    out["alternatives"] = [{"route": r["id"], "preset": r.get("preset"), "title": r["title"], "matched": h} for _, r, h in ranked[1:4]]
    out["read"] = [os.path.join(ROOT, "docs", "PLAYBOOK.md")]
    if prof["support"] != "measured":
        out["warning"] = "%s: %s" % (prof["title"], prof["support_note"])
    return out
