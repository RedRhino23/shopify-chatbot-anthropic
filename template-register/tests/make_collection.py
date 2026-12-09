"""Synthetic drawing collection for testing template_miner.py: three clients with three different border constructions,
plus an odd-sized sheet and a drawing with no border. No real data.   python tests/make_collection.py OUT_DIR"""
import os
import random
import sys

import ezdxf


def logo(doc):
    b = doc.blocks.new("LOGO")
    b.add_lwpolyline([(0, 0), (30, 0), (30, 12), (0, 12)], close=True)
    b.add_text("LOGO", dxfattribs={"height": 5}).set_placement((3, 3))


def title_block(m, W, H, ox, oy, rng, n, client_value):
    x = ox + W - 10 - 180
    for a, b in (((x, oy + 10), (x, oy + 60)), ((x, oy + 35), (ox + W - 10, oy + 35)), ((x + 60, oy + 10), (x + 60, oy + 35)),
                 ((x + 120, oy + 10), (x + 120, oy + 60)), ((x, oy + 60), (ox + W - 10, oy + 60))):
        m.add_line(a, b)
    m.add_arc((x + 150, oy + 47), 8, 0, 270)
    m.add_circle((x + 150, oy + 47), 3)
    m.add_text("DRAWING No.", dxfattribs={"height": 2}).set_placement((x + 2, oy + 28))
    m.add_text("REV", dxfattribs={"height": 2}).set_placement((x + 62, oy + 28))
    m.add_text("CLIENT:", dxfattribs={"height": 2}).set_placement((x + 2, oy + 54))
    m.add_text(client_value, dxfattribs={"height": 3.5}).set_placement((x + 18, oy + 52))
    m.add_text(f"D{rng.randint(10000, 99999)}M-{n}", dxfattribs={"height": 3.5}).set_placement((x + 2, oy + 18))
    m.add_text(rng.choice("ABCD"), dxfattribs={"height": 3.5}).set_placement((x + 62, oy + 18))
    m.add_text(rng.choice(["PUMP SKID", "RACK GA", "FLANGE", "BRACKET"]), dxfattribs={"height": 3.5}).set_placement((x + 2, oy + 40))
    m.add_blockref("LOGO", (x + 125, oy + 14))


def attrib_title(d, m, W, H, ox, oy, rng, n):
    """A title block that is one block with attributes: the values are the job's, the block is the template's."""
    x = ox + W - 10 - 180
    b = d.blocks.new("TITLEBLK")
    for a, bb in (((0, 0), (0, 50)), ((0, 25), (170, 25)), ((60, 0), (60, 25)), ((0, 50), (170, 50))):
        b.add_line(a, bb)
    for i, tag in enumerate(("DRAWING_NO", "REV", "TITLE", "CLIENT")):
        b.add_attdef(tag, (2 + (60 if tag == "REV" else 0), 6 if i < 2 else 30 + 8 * (i - 2)), dxfattribs={"height": 3.5})
    ins = m.add_blockref("TITLEBLK", (x, oy + 10))
    ins.add_auto_attribs({"DRAWING_NO": f"D{rng.randint(10000, 99999)}M-{n}", "REV": rng.choice("ABCD"),
                          "TITLE": rng.choice(["PUMP SKID", "RACK GA", "FLANGE"]), "CLIENT": "ATTRIB MINE"})


def make(path, kind, rng, n):
    d = ezdxf.new("R2010"); logo(d); m = d.modelspace()
    ox, oy = rng.randint(0, 800), rng.randint(0, 600)
    W, H = (297, 210) if kind == "odd" else (420, 297)
    if kind in ("lwpoly", "odd"):
        m.add_lwpolyline([(ox, oy), (ox + W, oy), (ox + W, oy + H), (ox, oy + H)], close=True)
    elif kind == "lines":
        for a, b in (((ox, oy), (ox + W, oy)), ((ox + W, oy), (ox + W, oy + H)), ((ox + W, oy + H), (ox, oy + H)), ((ox, oy + H), (ox, oy))):
            m.add_line(a, b)
    elif kind == "gappy":            # four lines that fall short of the corners by up to 0.8 mm
        g = 0.8
        for a, b in (((ox + g, oy), (ox + W - g, oy)), ((ox + W, oy + g), (ox + W, oy + H - g)), ((ox + W - g, oy + H), (ox + g, oy + H)), ((ox, oy + H - g), (ox, oy + g))):
            m.add_line(a, b)
    elif kind == "attrib":
        m.add_lwpolyline([(ox, oy), (ox + W, oy), (ox + W, oy + H), (ox, oy + H)], close=True)
    elif kind == "block":
        f = d.blocks.new("FRAME")
        f.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True)
        m.add_blockref("FRAME", (ox, oy))
    if kind == "attrib":
        attrib_title(d, m, W, H, ox, oy, rng, n)
    elif kind != "noborder":
        title_block(m, W, H, ox, oy, rng, n, "BIG MINE" if kind in ("lwpoly",) else "")
    for _ in range(rng.randint(2, 6)):     # drawing content, some of it strays into the title block area
        a = (ox + rng.uniform(30, 380), oy + rng.uniform(40, 270))
        m.add_line(a, (a[0] + rng.uniform(-60, 60), a[1] + rng.uniform(-20, 20)))
    if kind == "noborder":
        m.add_line((0, 0), (5, 5))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d.saveas(path)


def main(out):
    rng = random.Random(7)
    for i in range(6): make(f"{out}/CLIENTA/J{i}.dxf", "lwpoly", rng, i)
    for i in range(4): make(f"{out}/CLIENTB/J{i}.dxf", "lines", rng, i)
    for i in range(4): make(f"{out}/CLIENTC/J{i}.dxf", "block", rng, i)
    for i in range(4): make(f"{out}/CLIENTD/J{i}.dxf", "gappy", rng, i)
    for i in range(4): make(f"{out}/CLIENTE/J{i}.dxf", "attrib", rng, i)
    make(f"{out}/CLIENTB/odd.dxf", "odd", rng, 0)
    make(f"{out}/CLIENTB/noborder.dxf", "noborder", rng, 0)


if __name__ == "__main__":
    main(sys.argv[1])
