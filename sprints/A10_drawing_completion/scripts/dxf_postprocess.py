"""
dxf_postprocess.py — Sprint A10: repair FreeCAD headless DXF output
====================================================================

FreeCAD's TechDraw DXF writer (headless) has two cosmetic defects that this
module repairs in place:

1. Diameter dimensions: the dimension line and arrowheads collapse onto the
   circle centre, so CAD viewers show a floating text with no leader. Using the
   page geometry recorded by the renderer, each such block is rebuilt as a
   standard hole-callout leader: arrow on the hole edge, leader, landing.
2. Linear dimension text: always written horizontal and centred *on* the
   dimension line, so vertical dimensions show text struck through by their own
   line. Text is re-oriented in the ISO aligned style: parallel to the line,
   1 mm clear of it (vertical text reads from the right, left of the line).

Runs under system Python with `ezdxf`; returns a status dict and never raises
for a missing library.
"""

import math


def _degenerate(block):
    pts = []
    for e in block:
        t = e.dxftype()
        if t == "LINE":
            pts += [e.dxf.start, e.dxf.end]
        elif t == "SOLID":
            pts += [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
    if not pts:
        return True
    xs, ys = [p.x for p in pts], [p.y for p in pts]
    return (max(xs) - min(xs)) < 1e-6 and (max(ys) - min(ys)) < 1e-6


def repair_diameter_leaders(dxf_path, render_items, arrow_len=3.0, arrow_half_width=0.5):
    try:
        import ezdxf
    except ImportError:
        return {"status": "SKIPPED", "reason": "ezdxf not installed"}

    doc = ezdxf.readfile(dxf_path)
    repaired = []
    for item in render_items or []:
        geo = item.get("page_geometry")
        if not geo:
            continue
        name = "*" + geo["dxf_block"]
        if name not in doc.blocks:
            continue
        block = doc.blocks.get(name)
        if not _degenerate(block):
            continue

        cx, cy = geo["center"]
        r = geo["radius"]
        tx, ty = geo["text_anchor"]
        texts = [e for e in block if e.dxftype() in ("TEXT", "MTEXT")]
        height = texts[0].dxf.get("height", 3.5) if texts and texts[0].dxftype() == "TEXT" else 3.5

        # Landing: a horizontal line under the whole text; the leader meets its end nearer the hole.
        landing_y = ty - 1.0
        text_len = 0.6 * height * len(texts[0].dxf.text) if texts and texts[0].dxftype() == "TEXT" else 20.0
        land_x = tx + text_len / 2.0 + 1.0 if cx > tx else tx - text_len / 2.0 - 1.0
        dx, dy = land_x - cx, landing_y - cy
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        tip = (cx + ux * r, cy + uy * r)          # arrow tip on the hole edge
        base = (tip[0] + ux * arrow_len, tip[1] + uy * arrow_len)
        nx, ny = -uy, ux

        for e in list(block):
            if e.dxftype() in ("LINE", "SOLID"):
                block.delete_entity(e)
        block.add_solid([
            tip,
            (base[0] + nx * arrow_half_width, base[1] + ny * arrow_half_width),
            (base[0] - nx * arrow_half_width, base[1] - ny * arrow_half_width),
        ])
        block.add_line(base, (land_x, landing_y))
        far_x = tx - text_len / 2.0 - 1.0 if cx > tx else tx + text_len / 2.0 + 1.0
        block.add_line((land_x, landing_y), (far_x, landing_y))
        repaired.append(item.get("requirement_id"))

    if repaired:
        doc.saveas(dxf_path)
    return {"status": "REPAIRED" if repaired else "NOTHING_TO_REPAIR", "repaired": repaired}


def orient_linear_dimension_text(dxf_path, text_gap=1.0):
    """Place linear-dimension text parallel to and just clear of its dimension line."""
    try:
        import ezdxf
    except ImportError:
        return {"status": "SKIPPED", "reason": "ezdxf not installed"}

    doc = ezdxf.readfile(dxf_path)
    changed = []
    for dim in doc.modelspace().query("DIMENSION"):
        if dim.dxf.get("dimtype", 0) & 0x0F not in (0, 1):     # linear / aligned only
            continue
        name = dim.dxf.get("geometry")
        if not name or name not in doc.blocks:
            continue
        p2, p3, line_pt = dim.dxf.get("defpoint2"), dim.dxf.get("defpoint3"), dim.dxf.defpoint
        if p2 is None or p3 is None:
            continue
        angle = dim.dxf.get("angle")
        if angle is not None:
            # Rotated linear dimension: the dimension line direction is explicit.
            vertical = abs(math.sin(math.radians(angle))) > 0.5
        else:
            # Aligned dimension: the line follows the measured points.
            vertical = abs(p3.y - p2.y) > abs(p3.x - p2.x)
        for t in doc.blocks.get(name):
            if t.dxftype() != "TEXT":
                continue
            cur = t.dxf.align_point if t.dxf.hasattr("align_point") else t.dxf.insert
            if vertical:
                pos = (line_pt.x - text_gap, cur.y)
                t.dxf.rotation = 90.0
            else:
                pos = (cur.x, line_pt.y + text_gap)
                t.dxf.rotation = 0.0
            t.dxf.halign, t.dxf.valign = 1, 0                 # centre / baseline
            t.dxf.insert = pos
            t.dxf.align_point = pos
            dim.dxf.text_midpoint = pos
            changed.append(dim.dxf.text)
    if changed:
        doc.saveas(dxf_path)
    return {"status": "ORIENTED" if changed else "NOTHING_TO_ORIENT", "dimensions": changed}
