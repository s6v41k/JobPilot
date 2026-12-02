"""Reading order of a CV PDF: columns must be read one after the other, however the PDF stores its text boxes.
The CVs here are FICTIONAL test data."""
import pytest

from app.cv import read_cv, reading_order


def placed_pdf(items: list[tuple[int, int, str]]) -> bytes:
    """A one-page PDF with every text at its own (x, y) place, written in the ORDER GIVEN (like a design template)."""
    stream = "BT /F1 11 Tf\n" + "".join(f"1 0 0 1 {x} {y} Tm ({text}) Tj\n" for x, y, text in items) + "ET"
    objects = [
        "<</Type/Catalog/Pages 2 0 R>>",
        "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        f"<</Length {len(stream)}>>\nstream\n{stream}\nendstream",
        "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{off:010d} 00000 n \n" for off in offsets)
    out += f"trailer<</Root 1 0 R/Size {len(objects) + 1}>>\nstartxref\n{xref_at}\n%%EOF\n"
    return out.encode("latin-1")


# a two-column CV: name across the top, a narrow left column (skills, languages), a wide right column (jobs, school)
HEADER = [(40, 790, "JANE EXAMPLE"), (40, 772, "Student of Business Management")]
LEFT = [(40, 720, "SKILLS"), (40, 704, "Teamwork"), (40, 690, "Excel"), (40, 660, "LANGUAGES"), (40, 644, "Dutch native"),
        (40, 630, "English fluent")]
RIGHT = [(260, 720, "WORK EXPERIENCE"), (260, 704, "Waitress at Cafe Central, Gent"), (260, 690, "2024 to now, weekends"),
         (260, 660, "EDUCATION"), (260, 644, "Bachelor Business Management"), (260, 630, "Example University College")]


def words_in_order(text: str, *words: str) -> bool:
    positions = [text.find(w) for w in words]
    return all(p >= 0 for p in positions) and positions == sorted(positions)


def test_columns_are_read_one_after_the_other_even_when_the_pdf_stores_them_mixed_up():
    scrambled = RIGHT[3:] + LEFT[:3] + RIGHT[:3] + HEADER[::-1] + LEFT[3:]            # a design template's random order
    text = read_cv(placed_pdf(scrambled), "cv.pdf")
    # the name first, then the WHOLE left column, then the WHOLE right column
    assert words_in_order(text, "JANE EXAMPLE", "SKILLS", "Excel", "LANGUAGES", "English fluent", "WORK EXPERIENCE")
    assert words_in_order(text, "WORK EXPERIENCE", "Cafe Central", "EDUCATION", "Example University College")
    # the job stays together with its title, the school with its degree: nothing from the other column in between
    block = text[text.find("WORK EXPERIENCE"):text.find("EDUCATION")]
    assert "Teamwork" not in block and "Dutch" not in block


def test_a_single_column_pdf_keeps_its_order():
    lines = [(72, 760 - 18 * i, t) for i, t in enumerate(
        ["JANE EXAMPLE", "Profile", "A friendly business student.", "Experience", "Waitress at Cafe Central", "Education",
         "Bachelor Business Management"])]
    text = read_cv(placed_pdf(lines), "cv.pdf")
    assert words_in_order(text, "JANE EXAMPLE", "Profile", "Experience", "Waitress", "Education", "Bachelor")


# ---------------------------------------------------------------- the cutting itself (plain layout text)
TWO_COLUMNS = """\
  JANE EXAMPLE
  Student

  SKILLS                     WORK EXPERIENCE
  Teamwork                   Waitress, Cafe Central
  Excel                      2024 to now

  LANGUAGES                  EDUCATION
  Dutch                      Bachelor Business
"""


def test_reading_order_of_layout_text_with_a_header_and_two_columns():
    text = reading_order(TWO_COLUMNS)
    assert words_in_order(text, "JANE EXAMPLE", "SKILLS", "Excel", "LANGUAGES", "Dutch", "WORK EXPERIENCE", "Waitress",
                          "EDUCATION", "Bachelor")


def test_three_columns_are_read_left_to_right():
    layout = "A1        B1        C1\nA2        B2        C2\n"
    assert words_in_order(reading_order(layout), "A1", "A2", "B1", "B2", "C1", "C2")


def test_text_without_columns_is_left_alone_and_empty_text_is_fine():
    one = "First line\nSecond line, quite a bit longer than the first\n\nNew paragraph here"
    assert reading_order(one) == one
    assert reading_order("") == "" and reading_order("   \n  \n") == ""


@pytest.mark.parametrize("gap", [1, 2])
def test_a_narrow_gap_is_not_a_column_gutter(gap):
    line = "word" + " " * gap + "word"
    assert reading_order(f"{line}\n{line}\n{line}") == "\n".join([line] * 3)
