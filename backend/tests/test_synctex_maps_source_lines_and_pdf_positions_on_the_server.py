"""Guard: the server's SyncTeX lookups (agents' find_pdf_for_source / find_source_for_pdf) answer like
the browser's (frontend/src/lib/synctex, same fixture): forward with interpolation, inverse by the
innermost box, gzip or plain input, project-relative paths."""

import gzip

from sqa_papers.writing import synctex

PT = 65781.76


def sp(pt: float) -> int:
    return round(pt * PT)


SYNCTEX = "\n".join([
    "SyncTeX Version:1", "Input:1:./main.tex", "Input:2:./sections/intro.tex", "Output:pdf",
    "Magnification:1000", "Unit:1", "X Offset:0", "Y Offset:0", "Content:", "!120", "{1",
    f"[1,1:{sp(72)},{sp(72)}:{sp(400)},{sp(600)},0",
    f"(1,10:{sp(72)},{sp(72)}:{sp(400)},{sp(10)},0", f"x1,10:{sp(72)},{sp(72)}", f"g1,10:{sp(100)},{sp(72)}",
    f"k1,10:{sp(110)},{sp(72)}:{sp(3)}", ")",
    f"(2,5:{sp(72)},{sp(144)}:{sp(400)},{sp(10)},0", f"x2,5:{sp(72)},{sp(144)}", ")",
    f"(1,20:{sp(72)},{sp(216)}:{sp(400)},{sp(10)},0", f"x1,20:{sp(72)},{sp(216)}", ")",
    "]", "}1", "Postamble:",
]).encode()


def test_a_source_line_maps_to_its_page_and_box():
    sync = synctex.parse(gzip.compress(SYNCTEX))
    pos = synctex.forward(sync, "sections/intro.tex", 5)
    assert pos["page"] == 1 and abs(pos["y"] - 144) < 0.01
    x0, y0, x1, y1 = pos["rect"]
    assert abs(x0 - 72) < 0.01 and abs(y1 - 144) < 0.01 and y1 > y0 and x1 > x0


def test_lines_between_boxes_are_interpolated_and_unknown_files_are_none():
    sync = synctex.parse(SYNCTEX)
    assert abs(synctex.forward(sync, "main.tex", 15)["y"] - 144) < 0.01
    assert abs(synctex.forward(sync, "main.tex", 10)["y"] - 72) < 0.01
    assert synctex.forward(sync, "other.tex", 1) is None


def test_a_point_on_the_page_maps_to_the_source_line_under_it():
    sync = synctex.parse(SYNCTEX)
    assert synctex.inverse(sync, 1, 80, 214) == {"path": "main.tex", "line": 20}
    assert synctex.inverse(sync, 1, 75, 142) == {"path": "sections/intro.tex", "line": 5}
    assert synctex.inverse(sync, 2, 75, 142) is None
