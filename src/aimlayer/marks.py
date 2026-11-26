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
    boxes = []                  # [x0, y0, x1, y1, pixel count]
    for start in range(w * h):
        if not mask[start] or seen[start]:
            continue
        stack = [start]
        seen[start] = 1
        count = 0
        x0 = x1 = start % w
        y0 = y1 = start // w
        while stack:
            i = stack.pop()
            count += 1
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
        boxes.append([x0, y0, x1, y1, count])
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


WORD_GAP = 4             # letters of one word or label are at most this far apart ...
WORD_H = 20              # ... and no taller than this (button frames are 22+ px) ...
WORD_OVERLAP = 0.6       # ... and share most of their height (a baseline)
TEXT_RATIO = 1.8         # a box this many times wider than tall is text, not an icon ...
SPACE_FACTOR = 0.6       # ... and text boxes this close (x their height) are words of one label


def _join_words(boxes):
    """Second pass after _merge: join letters that _merge left apart (\"scripts\" became three
    boxes in a GTK file list, probe 2026-11-23). Only side-by-side boxes of text height are
    joined, so a toolbar button's taller border pieces do not chain icons together."""
    boxes = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        boxes.sort()
        for i, a in enumerate(boxes):
            for j in range(i + 1, len(boxes)):
                b = boxes[j]
                if b[0] - a[2] > max(WORD_GAP, int(SPACE_FACTOR * WORD_H)):
                    break
                ha, hb = a[3] - a[1] + 1, b[3] - b[1] + 1
                if ha > WORD_H or hb > WORD_H:
                    continue
                ov = min(a[3], b[3]) - max(a[1], b[1]) + 1
                gap = WORD_GAP
                wa, wb = a[2] - a[0] + 1, b[2] - b[0] + 1
                if wa >= TEXT_RATIO * ha and wb >= TEXT_RATIO * hb:
                    # two words of one label ("Annotation Properties…", a space apart); icons are
                    # about square and keep the narrow gap
                    gap = max(WORD_GAP, int(SPACE_FACTOR * max(ha, hb)))
                if ov >= WORD_OVERLAP * min(ha, hb) and b[0] - a[2] <= gap and a[0] - b[2] <= gap:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    boxes.pop(j)
                    changed = True
                    break
            if changed:
                break
    return boxes


LINE_THIN, LINE_LONG = 3, 40


def _line_or_panel(b):
    bw, bh = b[2] - b[0] + 1, b[3] - b[1] + 1
    return (min(bw, bh) <= LINE_THIN and max(bw, bh) > LINE_LONG) or bw > MAX_SIDE or bh > MAX_SIDE


DASH_THIN, DASH_GAP = 2, 12  # pieces of a broken border line: this thin, at most this far apart
                             # (letters touching the line cut it; text rows 24 px apart leave 14)


def _drop_dashes(comps):
    """Drop thin pieces that line up into a border LINE_LONG+ long. A window edge drawn as a
    broken line chained a column of list labels into one box (GRC block tree, probe 2026-11-23)."""
    drop = set()
    for axis in (0, 1):                     # 0: vertical pieces (thin in x), 1: horizontal
        lo, hi = (1, 3) if axis == 0 else (0, 2)
        groups = {}
        for i, c in enumerate(comps):
            if c[2 + axis] - c[axis] + 1 <= DASH_THIN:
                groups.setdefault(c[axis], []).append(i)
        for key in list(groups):
            idx = sorted(groups[key] + groups.get(key + 1, []), key=lambda i: comps[i][lo])
            run, start, end = [], None, None
            for i in idx + [None]:
                c = comps[i] if i is not None else None
                if c is not None and end is not None and c[lo] - end <= DASH_GAP:
                    run.append(i); end = max(end, c[hi])
                    continue
                if run and end - start + 1 >= LINE_LONG:
                    drop.update(run)
                if c is not None:
                    run, start, end = [i], c[lo], c[hi]
    return [c for i, c in enumerate(comps) if i not in drop]


HOLLOW_SIDE = 40         # a frame is at least this long on one side ...
HOLLOW_FILL = 0.15       # ... and has edges on at most this share of its box


def _drop_frames(comps):
    """Drop outlines (a button group's border, a dialog edge) that enclose other components.
    Merging works on boxes, so a frame's box swallows everything inside it: VLC's joined
    toolbar buttons became one mark and a dialog's close button vanished into the dialog
    (probe 2026-11-23). An empty frame (a blank text field) is kept: it is the target itself."""
    out = []
    for i, c in enumerate(comps):
        bw, bh = c[2] - c[0] + 1, c[3] - c[1] + 1
        if max(bw, bh) >= HOLLOW_SIDE and c[4] <= HOLLOW_FILL * bw * bh and any(
                j != i and c[0] <= d[0] and d[2] <= c[2] and c[1] <= d[1] and d[3] <= c[3]
                for j, d in enumerate(comps)):
            continue
        out.append(c[:4])
    return out


DOT_MAX, DOT_STEP = 4, 6     # "⋮" and "…" icons: dots this small, this far apart (centre to centre)


def _join_dots(comps):
    """Join three or more tiny dots in a straight row or column into one box. Each dot alone is
    a speck and was dropped, so the "⋮" menu button of Papers got no mark (2026-11-23)."""
    dots = [c for c in comps if c[2] - c[0] + 1 <= DOT_MAX and c[3] - c[1] + 1 <= DOT_MAX]
    if len(dots) < 3:
        return comps
    cen = [((c[0] + c[2]) / 2.0, (c[1] + c[3]) / 2.0) for c in dots]
    used, groups = set(), []
    for i in range(len(dots)):
        if i in used:
            continue
        for axis in (0, 1):                 # 0: a column (same x), 1: a row (same y)
            grp, last = [i], i
            while True:
                nxt = [j for j in range(len(dots)) if j not in grp and j not in used
                       and abs(cen[j][axis] - cen[last][axis]) <= 1
                       and 0 < cen[j][1 - axis] - cen[last][1 - axis] <= DOT_STEP]
                if not nxt:
                    break
                last = min(nxt, key=lambda j: cen[j][1 - axis])
                grp.append(last)
            if len(grp) >= 3:
                used.update(grp)
                groups.append(grp)
                break
    if not groups:
        return comps
    out = [c for k, c in enumerate(comps) if not any(c is dots[j] for g in groups for j in g)]
    for g in groups:
        bx = [dots[j] for j in g]
        out.append([min(b[0] for b in bx) - 2, min(b[1] for b in bx) - 2,
                    max(b[2] for b in bx) + 2, max(b[3] for b in bx) + 2] + ([0] if len(bx[0]) > 4 else []))
    return out


FLAT_TOL = 4             # neighbours this close in every channel belong to one flat fill
FILL_MIN, FILL_MAX = 16, 120   # side range of a button fill (keypad keys are 40-70 px)
FILL_SHARE = 0.45        # the fill covers at least this share of its box (a glyph leaves holes;
                         # a round title-bar button with its icon covers about 0.5)
FILL_RATIO = 5.0         # longest side at most this many times the shortest
FILL_SLACK = 6           # an edge box at most this much larger on each side is the same button
WORD_LABEL = 3.0         # a label this many times wider than tall is a word: its fill does not replace it


def _fill_boxes(im):
    """Boxes [x0, y0, x1, y1] of flat filled shapes (button backgrounds) found by colour, not by
    edges. Calculator and Tecla keys are filled a few levels lighter than the window, too soft
    for the edge filter: only their glyphs got marks, or none at all (Gate 7, 2026-11-25)."""
    from PIL import ImageChops
    w, h = im.size
    # a pixel is flat when its right, lower and both lower diagonal neighbours have its colour;
    # the diagonals keep a fill from leaking into the background at its corners
    step = None
    for dx, dy in ((-1, 0), (0, -1), (-1, -1), (1, -1)):
        d = ImageChops.difference(im, ImageChops.offset(im, dx, dy))
        step = d if step is None else ImageChops.lighter(step, d)
    r, g, b = step.split()
    step = ImageChops.lighter(ImageChops.lighter(r, g), b)
    # the border pixels compare with wrapped-around ones: never flat
    step.paste(255, (w - 1, 0, w, h))
    step.paste(255, (0, 0, 1, h))
    step.paste(255, (0, h - 1, w, h))
    mask = bytearray(step.point(lambda v: 1 if v <= FLAT_TOL else 0).tobytes())
    out = []
    for x0, y0, x1, y1, n in _components(mask, w, h):
        x0, x1, y1 = x0 - 1, x1 + 1, y1 + 1            # the fill's own rim fails the flat test
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if not (FILL_MIN <= bw <= FILL_MAX and FILL_MIN <= bh <= FILL_MAX):
            continue
        if max(bw, bh) > FILL_RATIO * min(bw, bh) or n < FILL_SHARE * bw * bh:
            continue
        if x0 <= 1 or y0 <= 1 or x1 >= w - 3 or y1 >= h - 3:
            continue                                   # cut by the image edge: size unknown
        if _contrast(im, x0, y0, x1, y1) < FILL_RING:
            continue                                   # a flat patch of a gradient or wallpaper
        out.append([x0, y0, x1, y1])
    return out


FILL_CONTRAST = 8        # the fill differs from what surrounds it by at least this (max channel) ...
FILL_RING = 0.6          # ... on at least this share of a ring around it


def _common(im, box):
    cols = im.crop(box).getcolors(1 << 16)
    return max(cols)[1] if cols else (0, 0, 0)


def _contrast(im, x0, y0, x1, y1):
    """Share of a 3 px ring just outside the box whose colour differs from the commonest colour
    inside by at least FILL_CONTRAST (largest channel difference). A button stands out all
    round; a patch of wallpaper cut out by a few drawn lines does not."""
    w, h = im.size
    inner = _common(im, (x0, y0, x1 + 1, y1 + 1))
    total = differ = 0
    for box in ((x0, max(0, y0 - 3), x1 + 1, y0), (x0, y1 + 1, x1 + 1, min(h, y1 + 4)),
                (max(0, x0 - 3), y0, x0, y1 + 1), (x1 + 1, y0, min(w, x1 + 4), y1 + 1)):
        if box[2] > box[0] and box[3] > box[1]:
            for n, c in im.crop(box).getcolors(1 << 16) or ():
                total += n
                if max(abs(a - b) for a, b in zip(inner, c)) >= FILL_CONTRAST:
                    differ += n
    return differ / float(total) if total else 0.0


CENTRE_SHARE = 0.2        # a label is the button's own when its centre is this close to the
                          # fill's centre (share of the fill's width and height)


def _centred(c, f):
    fw, fh = f[2] - f[0] + 1, f[3] - f[1] + 1
    return (abs(c[0] + c[2] / 2.0 - (f[0] + fw / 2.0)) <= CENTRE_SHARE * fw and
            abs(c[1] + c[3] / 2.0 - (f[1] + fh / 2.0)) <= CENTRE_SHARE * fh)


def _with_fills(cands, fills):
    """Use button fills as marks (x, y, w, h). A fill replaces the one label mark inside it, so
    the click goes to the button centre; a fill with no label inside is added; a fill with two or
    more marks inside (a tile with icon, text and arrow) is ignored, so it changes nothing there.
    An edge box that holds two or more fills of one size (title-bar buttons joined into one box,
    GRC, Gate 7) is split into them; fills of mixed sizes inside one box are flat parts of a
    picture (an emoji) and are dropped instead; a box that is just the same button's outline
    gives way to the fill."""
    def inside(c, f, slack=1):
        return (c[0] >= f[0] - slack and c[1] >= f[1] - slack and c[0] + c[2] - 1 <= f[2] + slack
                and c[1] + c[3] - 1 <= f[3] + slack)
    used, inner_of = [], {}
    for f in fills:
        inner = [i for i, c in enumerate(cands) if inside(c, f)]
        if len(inner) == 1 and cands[inner[0]][2] >= WORD_LABEL * cands[inner[0]][3]:
            # a word ("About Calculator") keeps its own mark: a menu row's fill can reach past
            # the row (143x54 seen in Calculator's menu, 2026-11-25), and the look-alike preview
            # for menu rows only works on the one-line text box
            continue
        if len(inner) == 1 and not _centred(cands[inner[0]], f):
            # a small control at the edge of a bigger flat area (the "x" of a chip or row) is its
            # own target: the fill centre would be a different control (review 2026-11-26)
            continue
        if len(inner) <= 1:
            inner_of[len(used)] = inner
            used.append(f)
    drop, parts = set(), set()
    for i, c in enumerate(cands):
        box = [c[0], c[1], c[0] + c[2] - 1, c[1] + c[3] - 1]
        held = [k for k, f in enumerate(used)
                if inside((f[0], f[1], f[2] - f[0] + 1, f[3] - f[1] + 1), box) and i not in inner_of[k]]
        if len(held) >= 2:
            sizes = [(used[k][2] - used[k][0], used[k][3] - used[k][1]) for k in held]
            if all(abs(s[0] - sizes[0][0]) <= 3 and abs(s[1] - sizes[0][1]) <= 3 for s in sizes):
                drop.add(i)                    # a row of like buttons joined into one box
            else:
                parts.update(held)             # flat parts of one picture (an emoji): keep the picture
        elif len(held) == 1 and all(abs(box[n] - used[held[0]][n]) <= FILL_SLACK for n in range(4)):
            drop.add(i)
    for k in range(len(used)):
        if k not in parts:
            drop.update(inner_of[k])
    out = [c for i, c in enumerate(cands) if i not in drop]
    out += [(f[0], f[1], f[2] - f[0] + 1, f[3] - f[1] + 1) for k, f in enumerate(used) if k not in parts]
    return out


BAR_THIN, BAR_LONG, BAR_STEP = 2, 20, 6   # "☰" menu icons: short thin bars stacked this close


def _join_bars(comps):
    """Join three or more short thin horizontal bars of the same length stacked one above the
    other into one box: the "☰" main-menu button of Calculator had no mark (each bar is a
    1-2 px hairline, dropped as such; 2026-11-25)."""
    bars = sorted((c for c in comps if c[3] - c[1] + 1 <= BAR_THIN and 4 <= c[2] - c[0] + 1 <= BAR_LONG),
                  key=lambda c: (c[0], c[1]))
    used, groups = set(), []
    for i, b in enumerate(bars):
        if id(b) in used:
            continue
        grp = [b]
        for c in bars[i + 1:]:
            last = grp[-1]
            if (id(c) not in used and abs(c[0] - b[0]) <= 1 and abs(c[2] - b[2]) <= 1
                    and 0 < c[1] - last[1] <= BAR_STEP):
                grp.append(c)
        if len(grp) >= 3:
            used.update(id(c) for c in grp)
            groups.append(grp)
    if not groups:
        return comps
    out = [c for c in comps if id(c) not in used]
    for g in groups:
        out.append([min(c[0] for c in g) - 2, g[0][1] - 2, max(c[2] for c in g) + 2, g[-1][3] + 2]
                   + ([0] if len(g[0]) > 4 else []))
    return out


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
    boxes = _join_words(_merge(_drop_frames(_drop_dashes(_join_bars(_join_dots(comps))))))
    cands = []
    for x0, y0, x1, y1 in boxes:
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if bw < MIN_SIDE and bh < MIN_SIDE:
            continue                                   # specks
        if min(bw, bh) <= 2:
            continue                                   # hairlines: a 1-2 px edge is never a target
        if bw > MAX_SIDE or bh > MAX_SIDE:
            continue                                   # panels, separators, the whole window
        if bw >= w - 4 or bh >= h - 4:
            continue
        cands.append((x0, y0, bw, bh))
    cands = _with_fills(cands, _fill_boxes(im))
    ax, ay = aim if aim else (w / 2.0, h / 2.0)
    # A box that contains the aim point comes first (smallest such box first); then the others by
    # distance to their centre. Papers' context menu, 2026-11-24: the aim lay inside "Properties…"
    # but the centre of "Remove Annotation" one row below was nearer, so that became mark 1.
    def _rank(b):
        inside = b[0] <= ax < b[0] + b[2] and b[1] <= ay < b[1] + b[3]
        d2 = (b[0] + b[2] / 2.0 - ax) ** 2 + (b[1] + b[3] / 2.0 - ay) ** 2
        return (0, b[2] * b[3]) if inside else (1, d2)
    cands.sort(key=_rank)
    out = []
    for n, (x0, y0, bw, bh) in enumerate(cands[:limit], 1):
        out.append({"n": n, "x": x0, "y": y0, "w": bw, "h": bh,
                    "cx": x0 + bw // 2, "cy": y0 + bh // 2})
    return out


TAG_FONT_PX = 13          # the old 6 px bitmap digits were misread 4 times in Gate 4 (2026-11-23)


def _tag_font():
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=TAG_FONT_PX)
    except TypeError:                                   # Pillow < 10.1
        return ImageFont.load_default()


def draw_marks(png, marks):
    """PNG of the image with a thin box and a readable number tag for each mark. A tag goes above
    its box, or to its left or right when that place is taken by an earlier tag."""
    from PIL import ImageDraw
    im = _load(png)
    d = ImageDraw.Draw(im)
    font = _tag_font()
    placed = []
    for m in marks:
        x0, y0, x1, y1 = m["x"] - 1, m["y"] - 1, m["x"] + m["w"], m["y"] + m["h"]
        d.rectangle((x0, y0, x1, y1), outline=(255, 0, 255))
    for m in marks:
        x0, y0, x1, y1 = m["x"] - 1, m["y"] - 1, m["x"] + m["w"], m["y"] + m["h"]
        tag = str(m["n"])
        l, t, r, b = d.textbbox((0, 0), tag, font=font)
        tw, th = r - l + 4, b - t + 3
        W, H = im.size
        above = y0 - th if y0 >= th else min(y1 + 1, H - th)
        mid = max(0, min((y0 + y1 - th) // 2, H - th))
        spots = [(max(0, min(x0, W - tw)), above),          # above the box, left aligned
                 (max(0, x0 - tw), mid),                    # left of the box
                 (min(W - tw, x1 + 1), mid)]                # right of the box
        tx, ty = spots[0]
        for cand in spots:              # a tag next to its own box, never pushed onto another row
            if not any(cand[0] < px1 and px0 < cand[0] + tw and cand[1] < py1 and py0 < cand[1] + th
                       for px0, py0, px1, py1 in placed):
                tx, ty = cand
                break
        placed.append((tx, ty, tx + tw, ty + th))
        d.rectangle((tx, ty, tx + tw - 1, ty + th - 1), fill=(255, 0, 255))
        d.text((tx + 2 - l, ty + 1 - t), tag, fill=(255, 255, 255), font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
