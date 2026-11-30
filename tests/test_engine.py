import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from zevo import engine as E  # noqa: E402
from zevo.selftest import run  # noqa: E402


def _item(w, h, **settings):
    return E.ImageItem("x.jpg", "raster", w, h, 96.0, "JPEG", settings=E.PageSettings(**settings))


def test_selftest_passes():
    assert run() == 0


def test_match_image_page_equals_image():
    lay = E.compute_layout(_item(960, 480))
    assert (round(lay.page_w), round(lay.page_h)) == (720, 360)


def test_match_image_forced_portrait_rotates():
    lay = E.compute_layout(_item(960, 480, orientation="portrait"))
    assert lay.page_h > lay.page_w and lay.rotation == 90


def test_a4_auto_orientation_follows_image():
    land = E.compute_layout(_item(2000, 1000, page_size="A4"))
    port = E.compute_layout(_item(1000, 2000, page_size="A4"))
    assert land.page_w > land.page_h
    assert port.page_h > port.page_w


def test_fit_stays_inside_margins_and_fill_covers():
    fit = E.compute_layout(_item(2000, 1000, page_size="A4", orientation="portrait", margin_mm=10))
    bx, by, bw, bh = fit.box
    x, y, w, h = fit.img
    assert x >= bx - 1e-6 and y >= by - 1e-6 and w <= bw + 1e-6 and h <= bh + 1e-6
    fill = E.compute_layout(_item(2000, 1000, page_size="A4", orientation="portrait", fit="fill"))
    assert fill.img[2] >= fill.box[2] - 1e-6 and fill.img[3] >= fill.box[3] - 1e-6


def test_rotation_matrices_cover_rect():
    rect = (10, 20, 100, 50)
    for r in (0, 90, 180, 270):
        a, b, c, d, e, f = E.image_matrix(rect, r)
        corners = [(a * u + c * v + e, b * u + d * v + f) for u in (0, 1) for v in (0, 1)]
        xs, ys = sorted(p[0] for p in corners), sorted(p[1] for p in corners)
        assert (xs[0], xs[-1], ys[0], ys[-1]) == (10, 110, 20, 70)


def test_natural_sort_matches_explorer():
    names = ["img10.jpg", "img2.jpg", "IMG1.png", "img2 (1).jpg", "a.jpg"]
    assert sorted(names, key=E.natural_key) == ["a.jpg", "IMG1.png", "img2 (1).jpg", "img2.jpg", "img10.jpg"]


def test_version_compare():
    from zevo.updater import is_newer

    assert is_newer("1.1.0", "1.0.1")
    assert is_newer("v2.0", "1.9.9")
    assert not is_newer("1.0.1", "1.0.1")
    assert not is_newer("1.0.0", "1.0.1")
