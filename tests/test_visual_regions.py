import pymupdf as pdf
import pytest

from visual.corpus import files, manifest
from visual.regions import plan, preview, project, slot


def test_routing_and_rotated_highlight():
    raw = files()["guide-b.pdf"]
    regions = plan(raw)
    assert [(r["page"], r["method"]) for r in regions] == [
        (1, "image"),
        (2, "image"),
        (3, "image"),
        (4, "native"),
        (4, "image"),
        (5, "native"),
    ]
    r = regions[0]
    assert r["box"] == pytest.approx(manifest()["cases"]["B2"]["box"])
    assert r["rotation"] == 90
    assert r["display_box"] == pytest.approx([348, 92, 464, 1108])
    png, meta = preview(raw, 1, "OCR transcription | " + r["id"] + " | checked", "transcription")
    assert meta["method"] == "ocr"
    image = pdf.Pixmap(png)
    assert (image.width, image.height) == (meta["width"], meta["height"])
    x, y = map(int, meta["display_box"][:2])
    assert image.pixel(x, y) == pytest.approx((204, 81, 5), abs=3)
    assert image.pixel(x - 10, y - 10) == (255, 255, 255)
    assert png.startswith(b"\x89PNG")
    with pytest.raises(ValueError):
        preview(raw, 2, "OCR transcription | " + r["id"] + " | checked", "transcription")


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_projection_and_scaling(angle):
    with pdf.open() as doc:
        page = doc.new_page(width=600, height=400)
        page.set_rotation(angle)
        original = [25, 63, 91, 122]
        for scale in (1, 1.5, 2):
            screen = project(page, original, scale)
            assert list((pdf.Rect(screen) / scale) * page.derotation_matrix) == pytest.approx(
                original
            )


def test_limits_and_busy():
    with pytest.raises(ValueError):
        plan(b"x" * 1048577)
    with slot, pytest.raises(TimeoutError):
        plan(files()["leaf-a.pdf"])
    with pdf.open() as doc:
        for _ in range(13):
            doc.new_page()
        with pytest.raises(ValueError):
            plan(doc.tobytes())


def test_text_layer_wins_and_blank_fallback():
    with pdf.open() as doc:
        p = doc.new_page()
        p.insert_text((40, 80), "Short label")
        p.insert_image((0, 0, 180, 120), pixmap=p.get_pixmap(clip=pdf.Rect(0, 0, 180, 120)))
        doc.new_page()
        records = plan(doc.tobytes())
        assert [r["method"] for r in records] == ["native", "empty"]


def test_upright_crops_and_explicit_regions():
    from visual.regions import candidates, crop

    raw = files()["guide-b.pdf"]
    regions = plan(raw)
    auto = candidates(regions)
    assert [r["page"] for r in auto] == [1, 2, 3, 4]
    img = pdf.Pixmap(crop(raw, auto[0]["id"]))
    assert (img.width, img.height) == (1016, 116)
    dense = [dict(r, density="normal") for r in regions]
    assert candidates(dense) == []
    assert candidates(dense, [auto[0]["id"], regions[-1]["id"]]) == [dense[0]]
