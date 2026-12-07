"""
evidence_compare.py — Sprint A11: compare supplied evidence with the STEP-extracted one
=======================================================================================

The consistency gate used to check only the bounding box, holes and bosses. With
automatic extraction (extract_evidence.py) every recognised feature of the STEP
file is available, so a hand-written evidence file can be checked feature by
feature: a pocket, step, slot, boss, hole or corner treatment that the file gets
wrong, omits, or invents is reported before any LLM call.

Pure Python (runs under system Python and FreeCAD Python).
"""

TOL = 0.05


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _close(a, b, tol=TOL):
    return _num(a) and _num(b) and abs(float(a) - float(b)) <= tol


def _pockets(features):
    return [(k, v) for k, v in sorted((features or {}).items())
            if isinstance(v, dict) and "pocket" in str(v.get("type", "")).lower()]


def _treatment(features, word):
    for k, v in sorted((features or {}).items()):
        if isinstance(v, dict) and word in str(v.get("type", "")).lower():
            return k, v
    return None, None


def _match_by_centre(items, target, keys=("center_x", "center_y")):
    return [i for i in items if all(_close(i.get(k), target.get(k)) for k in keys)]


def compare_evidence(extracted, provided, tol=TOL):
    """
    Returns (checks, mismatches). Attributes the supplied evidence leaves out
    are not checked; every feature the STEP file has must be described, and
    every described feature must exist.
    """
    checks, mismatches = [], []
    ex = (extracted.get("geometry") or {}).get("features") or {}
    pv = (provided.get("geometry") or {}).get("features") or {}

    def check(name, ok, evidence, step):
        checks.append({"check": name, "evidence": evidence, "step": step, "ok": bool(ok)})
        if not ok:
            mismatches.append(f"{name}: evidence {evidence} != STEP {step}")

    def compare_attrs(label, e_item, s_item, attrs):
        for a in attrs:
            if a in e_item and e_item[a] is not None:
                ev, sv = e_item[a], (s_item or {}).get(a)
                ok = _close(ev, sv, tol) if _num(ev) else (str(ev).lower() == str(sv).lower())
                check(f"{label}.{a}", ok, ev, sv)

    # Holes: match by centre and diameter; type, depth, counterbore and countersink when stated.
    e_holes, s_holes = pv.get("holes") or [], ex.get("holes") or []
    for h in e_holes:
        m = [s for s in _match_by_centre(s_holes, h) if _close(s.get("diameter"), h.get("diameter"))]
        check(f"hole HOLE-{h.get('id')} present", len(m) == 1, [h.get("diameter"), h.get("center_x"), h.get("center_y")], len(m))
        if len(m) == 1:
            attrs = ["counterbore_diameter", "counterbore_depth", "countersink_diameter", "countersink_angle"]
            if str(h.get("type", "")) in ("through_hole", "blind_hole"):
                attrs.insert(0, "type")
            if h.get("type") == "blind_hole":
                attrs.append("depth_z")
            compare_attrs(f"HOLE-{h.get('id')}", h, m[0], attrs)
    check("hole count", len(e_holes) == len(s_holes), len(e_holes), len(s_holes))

    # Bosses and slots.
    for key, label, attrs in (("bosses", "BOSS", ("diameter", "height_z", "base_z")),
                              ("slots", "SLOT", ("width", "center_distance", "axis", "type"))):
        e_list, s_list = pv.get(key) or [], ex.get(key) or []
        for item in e_list:
            m = _match_by_centre(s_list, item)
            check(f"{label}-{item.get('id')} present", len(m) == 1, [item.get("center_x"), item.get("center_y")], len(m))
            if len(m) == 1:
                compare_attrs(f"{label}-{item.get('id')}", item, m[0], attrs)
        check(f"{key} count", len(e_list) == len(s_list), len(e_list), len(s_list))

    # Bolt circles: match by centre; PCD, count and member holes.
    e_bc, s_bc = pv.get("bolt_circles") or [], ex.get("bolt_circles") or []
    for bc in e_bc:
        m = _match_by_centre(s_bc, bc)
        check(f"bolt circle {bc.get('id')} present", len(m) == 1, [bc.get("center_x"), bc.get("center_y")], len(m))
        if len(m) == 1:
            compare_attrs(f"bolt circle {bc.get('id')}", bc, m[0], ("diameter", "count", "hole_diameter"))
            if bc.get("hole_ids") is not None:
                check(f"bolt circle {bc.get('id')}.hole_ids", sorted(bc["hole_ids"]) == sorted(m[0].get("hole_ids") or []),
                      sorted(bc["hole_ids"]), sorted(m[0].get("hole_ids") or []))
    check("bolt circle count", len(e_bc) == len(s_bc), len(e_bc), len(s_bc))

    # Pockets.
    e_p, s_p = _pockets(pv), _pockets(ex)
    s_items = [v for _, v in s_p]
    for k, p in e_p:
        m = _match_by_centre(s_items, p)
        check(f"{k} present", len(m) == 1, [p.get("center_x"), p.get("center_y")], len(m))
        if len(m) == 1:
            # A stated corner_radius with no rounded corners in the STEP compares against None and fails.
            compare_attrs(k, p, m[0], ("length_x", "width_y", "depth_z", "corner_radius"))
    check("pocket count", len(e_p) == len(s_p), len(e_p), len(s_p))

    # Steps: compare by height.
    e_s, s_s = pv.get("steps") or [], ex.get("steps") or []
    for st in e_s:
        m = [s for s in s_s if _close(s.get("height_z"), st.get("height_z"))]
        check(f"{st.get('step_id')} present", len(m) >= 1, st.get("height_z"), [s.get("height_z") for s in s_s])
        if len(m) == 1:
            compare_attrs(str(st.get("step_id")), st, m[0], ("length_x", "width_y"))
    check("step count", len(e_s) == len(s_s), len(e_s), len(s_s))

    # Corner treatments.
    for word, size_key in (("fillet", "radius"), ("chamfer", "size")):
        ek, ev = _treatment(pv, word)
        sk, sv = _treatment(ex, word)
        check(f"corner {word}s present", (ev is None) == (sv is None),
              ev.get(size_key) if ev else None, sv.get(size_key) if sv else None)
        if ev and sv:
            compare_attrs(f"{ek}", ev, sv, (size_key, "count"))

    return checks, mismatches
