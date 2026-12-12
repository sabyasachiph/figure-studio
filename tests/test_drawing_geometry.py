"""Page-space geometry for rotated icons and tapered beams."""
import pytest
from PySide6.QtCore import QRectF

from figstudio.gui import drawing
from figstudio.shapes import Shape


@pytest.mark.parametrize("handle,opposite", [("tl", "br"), ("tr", "bl"), ("br", "tl"), ("bl", "tr"),
                                             ("l", "r"), ("t", "b"), ("r", "l"), ("b", "t")])
def test_rotated_resize_keeps_opposite_handle_fixed(handle: str, opposite: str) -> None:
    icon = Shape("icon", 10, 20, 20, 8, rotation=37, icon="optics/laser")
    rect = QRectF(icon.x, icon.y, icon.w, icon.h)
    before = drawing.handles(rect, rotation=icon.rotation)
    # Pull each grip twice as far from the opposite grip, then past it.
    anchor = before[opposite]
    for factor in (2, -1):
        target = anchor + (before[handle] - anchor) * factor
        result = drawing.resized(icon, handle, *target.toTuple())
        after = drawing.handles(result, rotation=icon.rotation)
        assert after[opposite].toTuple() == pytest.approx(anchor.toTuple())
        if factor == 2:
            assert after[handle].toTuple() == pytest.approx(target.toTuple())
        else:
            assert min(result.width(), result.height()) == pytest.approx(1)
        if len(handle) == 2:
            assert result.height() / result.width() == pytest.approx(icon.h / icon.w)
        elif handle in ("l", "r"):
            assert result.height() == pytest.approx(icon.h)
        else:
            assert result.width() == pytest.approx(icon.w)


def test_tapered_beam_hit_stops_at_flat_end() -> None:
    beam = Shape("beam", 50, 20, -40, 0, stroke=None, beam_start_mm=12, beam_end_mm=0)
    assert drawing.hit(beam, 49, 25, 0.1)
    assert not drawing.hit(beam, 51, 20, 0.1)
    assert not drawing.hit(beam, 11, 25, 0.1)
