import pytest

from app.services.cv_text import MAX_CV_BYTES, CvTextError, extract_cv_text
from tests.cv_factory import cv_lines, make_docx, make_pdf


def test_docx_reads_header_paragraphs_and_tables_in_order() -> None:
    text = extract_cv_text("cv.DOCX", make_docx())
    assert text.startswith("Jane Akello | jane.akello@example.com")
    assert "2021 – Present | Software Developer, Acme Systems Ltd, Kampala" in text
    assert text.index("Work Experience") < text.index("Acme Systems") < text.index("Education")
    assert "Makerere University" in text


def test_pdf_text() -> None:
    text = extract_cv_text("cv.pdf", make_pdf(cv_lines()))
    assert "jane.akello@example.com" in text
    assert "Makerere University" in text


@pytest.mark.parametrize("name", ["cv.doc", "cv.txt", "cv", None])
def test_rejects_other_types(name: str | None) -> None:
    with pytest.raises(CvTextError, match="PDF or Word"):
        extract_cv_text(name, b"x")


def test_rejects_large_files() -> None:
    with pytest.raises(CvTextError, match="5 MB"):
        extract_cv_text("cv.pdf", b"0" * (MAX_CV_BYTES + 1))


def test_rejects_scans_and_broken_files() -> None:
    with pytest.raises(CvTextError, match="scanned"):
        extract_cv_text("cv.pdf", make_pdf(["Jane"]))
    with pytest.raises(CvTextError, match="could not open"):
        extract_cv_text("cv.pdf", b"%PDF-1.4 garbage")
    with pytest.raises(CvTextError, match="could not open"):
        extract_cv_text("cv.docx", b"not a zip")
