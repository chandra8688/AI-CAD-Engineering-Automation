"""
hole_callouts.py — hole callout wording shared by the mock, the prompt and the validator (A11)
=============================================================================================

One callout per group of identical holes (same diameter, type, depth for blind
holes, counterbore and countersink). Text form:

    through        4x Ø10.0 THRU
    blind          1x Ø8.0 x 6.0 DEEP
    counterbore    2x Ø6.6 THRU, CBORE Ø11.0 x 6.5 DEEP
    countersink    2x Ø4.5 THRU, CSK Ø9.0 x 90°
    bolt circle    4x Ø5.5 THRU EQ SP ON Ø44.0 PCD

The validator accepts any wording as long as every number it contains is one
of the trusted values and every required value is stated.
"""

import re

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
TOL = 1e-6


def _f(value):
    return f"{float(value):.1f}"


def hole_signature(hole):
    """Holes with equal signatures are called out together."""
    def r(key):
        v = hole.get(key)
        return None if v is None else round(float(v), 4)
    blind = hole.get("type") == "blind_hole"
    return (r("diameter"), str(hole.get("type") or ""), r("depth_z") if blind else None,
            r("counterbore_diameter"), r("counterbore_depth"), r("countersink_diameter"), r("countersink_angle"))


def hole_groups(holes):
    """signature -> sorted list of 'HOLE-<id>' feature ids."""
    groups = {}
    for h in holes or []:
        groups.setdefault(hole_signature(h), []).append(f"HOLE-{h['id']}")
    return {k: sorted(v, key=_id_key) for k, v in groups.items()}


def _id_key(fid):
    m = re.search(r"(\d+)$", fid)
    return (fid.rstrip("0123456789"), int(m.group(1)) if m else 0)


def bolt_circle_for(hole_id, features):
    """The bolt circle (evidence dict) a hole ('H3' or 'HOLE-H3') belongs to, if any."""
    hid = hole_id[5:] if str(hole_id).startswith("HOLE-") else hole_id
    for bc in (features or {}).get("bolt_circles") or []:
        if hid in (bc.get("hole_ids") or []):
            return bc
    return None


def callout_text(hole, count, bolt_circle=None):
    text = f"{count}x Ø{_f(hole['diameter'])}"
    if hole.get("type") == "blind_hole":
        text += f" x {_f(hole['depth_z'])} DEEP" if hole.get("depth_z") is not None else ""
    else:
        text += " THRU"
    if hole.get("counterbore_diameter") is not None:
        text += f", CBORE Ø{_f(hole['counterbore_diameter'])} x {_f(hole['counterbore_depth'])} DEEP"
    if hole.get("countersink_diameter") is not None:
        text += f", CSK Ø{_f(hole['countersink_diameter'])} x {float(hole['countersink_angle']):g}°"
    if bolt_circle is not None:
        text += f" EQ SP ON Ø{_f(bolt_circle['diameter'])} PCD"
    return text


def callout_text_problem(fid, hole, count, text, bolt_circle=None):
    """None if `text` states this hole group correctly, else a rejection reason."""
    numbers = [float(n) for n in _NUMBER_RE.findall(text)]

    def has(value):
        return any(abs(n - float(value)) <= TOL for n in numbers)

    required = []
    if hole.get("type") == "blind_hole" and hole.get("depth_z") is not None:
        required.append(("depth", hole["depth_z"]))
    for key, label in (("counterbore_diameter", "counterbore diameter"), ("counterbore_depth", "counterbore depth"),
                       ("countersink_diameter", "countersink diameter"), ("countersink_angle", "countersink angle")):
        if hole.get(key) is not None:
            required.append((label, hole[key]))
    for label, value in required:
        if not has(value):
            return f"Wrong callout text {fid}: '{text}' does not state the {label} {value}"

    upper = text.upper()
    if hole.get("type") == "blind_hole" and "THRU" in upper:
        return f"Wrong callout text {fid}: '{text}' says THRU but the hole is blind ({hole.get('depth_z')} deep)"
    if hole.get("type") == "through_hole" and "DEEP" in upper and hole.get("counterbore_diameter") is None:
        return f"Wrong callout text {fid}: '{text}' gives a depth but the hole is through"

    allowed = {float(hole["diameter"]), float(count)} | {float(v) for _, v in required}
    if bolt_circle is not None and bolt_circle.get("diameter") is not None:
        allowed.add(float(bolt_circle["diameter"]))
    stray = [n for n in numbers if all(abs(n - a) > TOL for a in allowed)]
    if stray:
        return f"Wrong callout text {fid}: '{text}' contains values not in evidence: {stray}"
    if "PCD" in upper and bolt_circle is None:
        return f"Wrong callout text {fid}: '{text}' states a PCD but the hole is not on a bolt circle"
    return None
