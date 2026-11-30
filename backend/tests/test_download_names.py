"""The name a lesson handout is saved under."""
from urllib.parse import unquote

from app.services.download_names import content_disposition, download_filename


def test_a_title_that_already_has_the_extension_is_not_doubled():
    assert download_filename(
        "Utah Life Brand Guide 2.0.pdf", "guide.pdf", "application/pdf",
    ) == "Utah Life Brand Guide 2.0.pdf"


def test_the_extension_comes_from_the_stored_filename():
    assert download_filename("Utah Life Brand Guide 2.0", "guide.PDF") \
        == "Utah Life Brand Guide 2.0.pdf"


def test_the_extension_comes_from_the_content_type_when_the_filename_has_none():
    assert download_filename("Notes", None, "application/pdf") == "Notes.pdf"
    assert download_filename("Photo", "upload", "image/jpeg") == "Photo.jpg"


def test_invalid_filename_characters_are_removed_and_an_en_dash_stays():
    assert download_filename('Q1 – Plan: "draft"/v2', "plan.pdf") == "Q1 – Plan draftv2.pdf"


def test_the_header_keeps_an_ascii_name_and_an_rfc_5987_utf8_name():
    name = download_filename("Utah Life – Brand Guide", "guide.pdf")
    header = content_disposition(name)
    assert 'filename="Utah Life - Brand Guide.pdf"' in header
    star = header.split("filename*=UTF-8''", 1)[1]
    assert unquote(star) == "Utah Life – Brand Guide.pdf"
    assert ".pdf.pdf" not in header
