# Sign-off page (pipeline step 11)

One page per drawing that gathers every automatic check, so a drafter can deal with each finding before it issues. Nothing issues unchecked.

    python signoff/signoff_report.py result.dxf --out signoff_J1234.html [--source client.pdf] [--purpose sales|manufacture] [--before old.dxf] [--sisters a.dxf b.dxf]

It runs, on the result DXF:
- `dr_check.py`: orphan lines, stray lines, dimensions that measure to nothing, sister-drawing and before/after comparison.
- `as1100-profile/as1100_201_checks.py`: text checks that cite AS 1100.201 and AS 1101.3 clauses, and house rule R-009 for N.T.S.
- `as1100-profile/weld_symbol_check.py`: weld symbol blocks against AS 1101.3 Appendix B, including the perpendicular-leg rule.
- with `--source`, `overlay-check/overlay_check.py`: the client's PDF against our drawing (missing and extra line work, numbers that differ or moved), with the overlay picture embedded.

The page is one self-contained html file (no network). Each finding has Fixed or "Accepted, reason" and a note; an accepted finding with no reason stays open. A name is needed before it says "Ready to sign off". The page keeps ticks in the browser and has a button to copy the sign-off as text for the job record. The script exits 1 if any check found an error, so the drawing code can stop a hand-back, but the page, not the script, is where a person decides.

It does not change the drawing, and it never decides for the drafter.

Test: `python signoff/tests/test_signoff.py` (also drives the page in a headless browser if node and playwright are present).

Fixed on the way (09/12/2026): `dr_check.py` reported the edges of a closed polyline (a plain rectangle) as isolated lines, because edges of the same polyline were not counted as touching each other. Each edge now has its own id, so only genuinely free ends are reported.
