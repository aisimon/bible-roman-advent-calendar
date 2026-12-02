"""Extract verse text (EN + ZH) and the main icon (EN PDF) for each advent day.

Usage:  python tools/extract.py      (needs: pip install pymupdf)
Writes: text.json and icons/dayNN.svg
"""
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
EN = ROOT / "source/Romans_Advent_Calendar_24_Cards.pdf"
ZH = ROOT / "source/Romans_Advent_Calendar_Chinese.pdf"


def boxes(page):
    """The 6 outer card rectangles on a page, in reading order."""
    big = [x["rect"] for x in page.get_drawings() if x["rect"].width > 200 and x["rect"].height > 200]
    outer = [r for r in big if not any(o != r and o.contains(r) for o in big)]
    return sorted(outer, key=lambda r: (round(r.y0), r.x0))


def cards(pdf):
    doc = pymupdf.open(pdf)
    for page in doc:
        for box in boxes(page):
            yield page, box


def lines(page, box):
    out = []
    for b in page.get_text("dict", clip=box)["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append((l["bbox"][1], t))
    return [t for _, t in sorted(out)]


def day_of(header):
    return int(re.search(r"(?:DAY|第)\s*(\d+)", header).group(1))


def split_ref(line):
    ref, _, version = [s.strip() for s in re.split(r"(•|·)", line, maxsplit=1)]
    return ref, version


def svg_for(page, box):
    """Main icon as SVG: drawings inside the card with a bold stroke (thin = decorative side stars)."""
    items = [x for x in page.get_drawings()
             if box.contains(x["rect"]) and x["rect"].width < 150 and (x.get("width") or 0) > 1.0]
    if not items:
        return None
    bb = pymupdf.Rect(items[0]["rect"])
    for x in items[1:]:
        bb |= x["rect"]
    pad = 2
    bb = pymupdf.Rect(bb.x0 - pad, bb.y0 - pad, bb.x1 + pad, bb.y1 + pad)
    f = lambda p: f"{p.x - bb.x0:.2f} {p.y - bb.y0:.2f}"
    paths = []
    for x in items:
        d, cur = [], None
        for it in x["items"]:
            op = it[0]
            if op == "l":
                if cur is None or abs(cur - it[1]) > 0.01:
                    d.append("M" + f(it[1]))
                d.append("L" + f(it[2])); cur = it[2]
            elif op == "c":
                if cur is None or abs(cur - it[1]) > 0.01:
                    d.append("M" + f(it[1]))
                d.append("C" + " ".join(f(p) for p in it[2:5])); cur = it[4]
            elif op == "re":
                r = it[1]
                d.append(f"M{f(r.tl)}L{f(r.tr)}L{f(r.br)}L{f(r.bl)}Z"); cur = None
            elif op == "qu":
                q = it[1]
                d.append(f"M{f(q.ul)}L{f(q.ur)}L{f(q.lr)}L{f(q.ll)}Z"); cur = None
        if x.get("closePath"):
            d.append("Z")
        fill = "currentColor" if x.get("fill") is not None else "none"
        stroke = "currentColor" if x.get("color") is not None else "none"
        paths.append(f'<path d="{"".join(d)}" fill="{fill}" stroke="{stroke}" stroke-width="{x.get("width") or 1:.2f}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {bb.width:.2f} {bb.height:.2f}" '
            f'fill="none" stroke-linecap="round" stroke-linejoin="round">' + "".join(paths) + "</svg>")


def main():
    data = {}
    icons = ROOT / "icons"
    icons.mkdir(exist_ok=True)
    for page, box in cards(EN):
        ls = lines(page, box)
        day = day_of(ls[0])
        ref, version = split_ref(ls[-1])
        data[day] = {"day": day, "ref": ref, "en": {"text": " ".join(ls[1:-1]), "version": version}}
        svg = svg_for(page, box)
        if svg:
            (icons / f"day{day:02d}.svg").write_text(svg)
            data[day]["icon"] = f"icons/day{day:02d}.svg"
    for page, box in cards(ZH):
        ls = lines(page, box)
        day = day_of(ls[0])
        zref, version = split_ref(ls[-1])
        data[day]["zh"] = {"text": "".join(ls[1:-1]), "version": version, "ref": zref}
    out = [data[d] for d in sorted(data)]
    (ROOT / "text.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    embed(out)
    print(f"{len(out)} days, {sum('icon' in d for d in out)} icons; embedded into index.html")


def embed(out):
    """Write the verse data into index.html so the page needs no fetch."""
    html_path = ROOT / "index.html"
    html = html_path.read_text(encoding="utf-8")
    payload = json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    new, n = re.subn(r'(<script type="application/json" id="days-data">).*?(</script>)',
                     lambda m: m.group(1) + payload + m.group(2), html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit('index.html: <script id="days-data"> block not found')
    html_path.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    main()
