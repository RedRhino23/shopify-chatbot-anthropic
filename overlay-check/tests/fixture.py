"""Small self-contained DXF for the overlay check self-test: border, outline, dimension-like numbers (one vertical), a patterned hatch,
and a dashed centre line. No real data.   python fixture.py OUT.dxf"""
import sys

import ezdxf


def build(path):
    d = ezdxf.new("R2010")
    d.linetypes.add("DASHDOT", pattern=[10.0, 6.0, -2.0, 0.5, -2.0], description="dash dot") if "DASHDOT" not in d.linetypes else None
    m = d.modelspace()
    m.add_lwpolyline([(10, 10), (410, 10), (410, 287), (10, 287)], close=True)
    m.add_lwpolyline([(60, 80), (260, 80), (260, 200), (60, 200)], close=True)
    m.add_circle((160, 140), 30)
    m.add_line((220, 60), (220, 215))      # a long solid line the missing-line test can remove
    m.add_line((110, 100), (110, 180))
    m.add_line((40, 140), (280, 140), dxfattribs={"linetype": "DASHDOT"})
    for x, y, s in ((140, 215, "525"), (140, 62, "364"), (276, 150, "426"), (40, 170, "258"), (300, 60, "27"), (320, 240, "1250")):
        m.add_text(s, dxfattribs={"height": 3.5}).set_placement((x, y))
    t = m.add_text("298", dxfattribs={"height": 3.5, "rotation": 90}); t.set_placement((52, 100))
    h = m.add_hatch(color=7); h.set_pattern_fill("ANSI31", scale=1.5)
    h.paths.add_polyline_path([(300, 100), (380, 100), (380, 160), (300, 160)], is_closed=True)
    m.add_text("SCALE N.T.S", dxfattribs={"height": 3}).set_placement((300, 30))
    d.saveas(path)


if __name__ == "__main__":
    build(sys.argv[1])
