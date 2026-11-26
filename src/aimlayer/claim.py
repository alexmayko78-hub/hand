"""claim: the controller's end-of-task report, with evidence the helper can check (v25).

All three false successes so far (Gate 3 T2, Gate 5 N8, Gate 7 P3) were "done" reports made
without looking at the result after the last click. A structured report that must name its
evidence cut false success sharply in a tool-use benchmark (Benchmarking Post-Failure Reporting,
arXiv 2609.35732: STATUS / EVIDENCE / LIMITATION / NEXT ACTION). Here the rule is enforced in code:

- status "done" needs at least one evidence image taken after the last real click: a zoom id
  ("z..") or the id of a shot that came back with a click ("s.."), each with the text the
  controller read on it ("reads", copied as shown, not inferred);
- without such an image the claim is refused and nothing is recorded: look at the result first;
- "failed" and "unverified" need no evidence;
- the evidence images are saved, so a judge can compare the words with the pictures.

The helper cannot read the words itself (no OCR); it checks that the controller looked after
acting, and keeps what it looked at. Self-contained so the GUI helper can load it as is.
"""
from __future__ import annotations

STATUSES = ("done", "failed", "unverified")
MAX_ITEMS = 4
MAX_READS = 300
MAX_TEXT = 500


class ClaimError(Exception):
    """Bad request."""


def _text(v, name, limit, required=False):
    if v is None and not required:
        return None
    if not isinstance(v, str) or not v.strip() or len(v) > limit:
        raise ClaimError("%s must be a non-empty string of at most %d characters" % (name, limit))
    return v.strip()


def claim(route, req, save=None):
    """route: the ZoomRoute (evidence(ref), last_click_at). save(png, task, ref) -> path or None.
    Returns the record, or a refusal (route "refused", recorded False)."""
    task = _text(req.get("task"), "task", 40, required=True)
    status = req.get("status")
    if status not in STATUSES:
        raise ClaimError("status must be one of %s" % ", ".join(STATUSES))
    items = req.get("evidence") or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ClaimError("evidence must be a list of at most %d items" % MAX_ITEMS)
    limitation = _text(req.get("limitation"), "limitation", MAX_TEXT)
    last = route.last_click_at
    out_items, fresh = [], 0
    for it in items:
        if not isinstance(it, dict):
            raise ClaimError('each evidence item is {"zoom": id, "reads": text} or {"shot": id, "reads": text}')
        ref = it.get("zoom") or it.get("shot")
        if not isinstance(ref, str):
            raise ClaimError("each evidence item needs a zoom or shot id")
        reads = _text(it.get("reads"), "reads", MAX_READS, required=True)
        ev = route.evidence(ref)
        row = {"id": ref, "reads": reads, "found": ev is not None}
        if ev is not None:
            row["after_last_click"] = last is None or ev[0] >= last
            fresh += row["after_last_click"]
            if save is not None:
                row["saved"] = save(ev[1], task, ref)
        out_items.append(row)
    if status == "done" and not fresh:
        why = ("no_evidence" if not items else
               "evidence_not_found" if not any(r["found"] for r in out_items) else
               "evidence_before_last_click")
        return {"op": "claim", "route": "refused", "recorded": False, "reason": why, "task": task,
                "evidence": out_items,
                "detail": "a done claim needs a zoom or click shot taken after your last click, with "
                          "the words you read on it. Zoom on the result (or use the shot your last "
                          "click returned), read it, then claim again. If you cannot see the result, "
                          "claim unverified or failed."}
    return {"op": "claim", "route": "claim", "recorded": True, "task": task, "status": status,
            "evidence": out_items, "limitation": limitation,
            "note": "recorded. The helper checked that you looked after acting, not that the words "
                    "are right; the judge compares them with the saved images."}
