"""Set-of-Mark candidates for a zoom image: find things that look like click targets (icons,
buttons, words), number them, and draw the numbers, so the controller picks a number instead of
reading pixel coordinates off an image (run G, 2026-11-21: five clicks about 50 px off).

Pillow only. Marks are boxes in zoom-image pixels; their centre is what click_in_zoom clicks.
A mark is a candidate, not a claim that it is the target: the controller still chooses.
"""
from __future__ import annotations

import io

EDGE_LEVEL = 40          # gradient strength that counts as an edge (0..255)
GROW = 2                 # px a component box grows by when merging neighbours
MIN_SIDE, MAX_SIDE = 6, 180
MAX_MARKS = 24


def _load(png):
    from PIL import Image
    return Image.open(io.BytesIO(png)).convert("RGB")


def _components(mask, w, h):
    """Bounding boxes (x0, y0, x1, y1) of 8-connected True pixels in a flat mask."""
    seen = bytearray(w * h)
    boxes = []
    for start in range(w * h):
        if not mask[start] or seen[start]:
            continue
        stack = [start]
        seen[start] = 1
        x0 = x1 = start % w
        y0 = y1 = start // w
        while stack:
            i = stack.pop()
            x, y = i % w, i // w
            if x < x0:
                x0 = x
            elif x > x1:
                x1 = x
            if y < y0:
                y0 = y
            elif y > y1:
                y1 = y
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                base = ny * w
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w:
                        j = base + nx
                        if mask[j] and not seen[j]:
                            seen[j] = 1
                            stack.append(j)
        boxes.append([x0, y0, x1, y1])
    return boxes


def _merge(boxes, grow=GROW):
    """Merge boxes that overlap after growing each by `grow` px, until stable."""
    boxes = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        out = []
        while boxes:
            a = boxes.pop()
            i = 0
            while i < len(boxes):
                b = boxes[i]
                if (a[0] - grow <= b[2] and b[0] - grow <= a[2] and
                        a[1] - grow <= b[3] and b[1] - grow <= a[3]):
                    a = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    boxes.pop(i)
                    changed = True
                else:
                    i += 1
            out.append(a)
        boxes = out
    return boxes


LINE_THIN, LINE_LONG = 3, 40


def _line_or_panel(b):
    bw, bh = b[2] - b[0] + 1, b[3] - b[1] + 1
    return (min(bw, bh) <= LINE_THIN and max(bw, bh) > LINE_LONG) or bw > MAX_SIDE or bh > MAX_SIDE


def find_marks(png, aim=None, limit=MAX_MARKS):
    """[{"n", "x", "y", "w", "h", "cx", "cy"}] in image pixels, nearest to `aim` (default: centre)
    first. Text lines and icons come out as one box each; the whole background does not."""
    from PIL import ImageFilter
    im = _load(png)
    w, h = im.size
    gray = im.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    # Edge pixels on the image border are artefacts of the filter.
    data = edges.load()
    mask = bytearray(w * h)
    for y in range(1, h - 1):
        row = y * w
        for x in range(1, w - 1):
            if data[x, y] > EDGE_LEVEL:
                mask[row + x] = 1
    # Window borders and separators are long thin lines; merged with their neighbours they
    # swallow every button they touch into one box that is then dropped as too big (Calculator
    # keypad, 2026-11-22: no marks at all). Drop them, and anything already too big, first.
    comps = [b for b in _components(mask, w, h) if not _line_or_panel(b)]
    boxes = _merge(comps)
    cands = []
    for x0, y0, x1, y1 in boxes:
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if bw < MIN_SIDE and bh < MIN_SIDE:
            continue                                   # specks
        if bw > MAX_SIDE or bh > MAX_SIDE:
            continue                                   # panels, separators, the whole window
        if bw >= w - 4 or bh >= h - 4:
            continue
        cands.append((x0, y0, bw, bh))
    ax, ay = aim if aim else (w / 2.0, h / 2.0)
    cands.sort(key=lambda b: (b[0] + b[2] / 2.0 - ax) ** 2 + (b[1] + b[3] / 2.0 - ay) ** 2)
    out = []
    for n, (x0, y0, bw, bh) in enumerate(cands[:limit], 1):
        out.append({"n": n, "x": x0, "y": y0, "w": bw, "h": bh,
                    "cx": x0 + bw // 2, "cy": y0 + bh // 2})
    return out


def draw_marks(png, marks):
    """PNG of the image with a thin box and a number tag for each mark."""
    from PIL import ImageDraw
    im = _load(png)
    d = ImageDraw.Draw(im)
    for m in marks:
        x0, y0, x1, y1 = m["x"] - 1, m["y"] - 1, m["x"] + m["w"], m["y"] + m["h"]
        d.rectangle((x0, y0, x1, y1), outline=(255, 0, 255))
        tag = str(m["n"])
        tw = 6 * len(tag) + 3
        tx = max(0, min(x0, im.size[0] - tw))
        ty = y0 - 11 if y0 >= 11 else min(y1 + 1, im.size[1] - 11)
        d.rectangle((tx, ty, tx + tw, ty + 10), fill=(255, 0, 255))
        d.text((tx + 2, ty - 1), tag, fill=(255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
