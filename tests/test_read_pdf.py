import pytest
from floorlab3d.build import build
from floorlab3d.model import LayerMap
from floorlab3d.read_pdf import ScannedPdfError, read_pdf

def test_groups_by_line_style(pdf):
    assert len(read_pdf(pdf()).groups) >= 4

def test_bezier_swing_becomes_arc(pdf):
    d = read_pdf(pdf())
    assert len(d.arcs) == 4
    assert all(a.sweep == pytest.approx(90, abs=1) for a in d.arcs)

def test_labels_include_vertical_and_multiword(pdf):
    texts = [l.text for l in read_pdf(pdf()).labels]
    assert "Bedroom 1" in texts and texts.count("4000") == 2 and "3000" in texts and "7000" in texts

def test_filled_glyph_shapes_are_not_linework(pdf):
    assert len(read_pdf(pdf(text_as_paths=True)).arcs) == 4

def test_scanned_is_refused(pdf):
    with pytest.raises(ScannedPdfError, match="picture"):
        read_pdf(pdf(scanned=True))

def test_multipage_is_noted(pdf):
    assert any(n.code == "more_pages" for n in read_pdf(pdf(pages=2)).notes)

def test_unreadable_pdf_is_a_value_error(tmp_path):
    (tmp_path / "x.pdf").write_bytes(b"nope")
    with pytest.raises(ValueError, match="PDF"):
        read_pdf(tmp_path / "x.pdf")
