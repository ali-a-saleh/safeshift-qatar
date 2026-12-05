import pytest

from safeshift.ingest.grid import QATAR_BBOX, chunked, qatar_grid


def test_grid_covers_bbox_corners() -> None:
    points = qatar_grid(0.1)
    south, west, north, east = QATAR_BBOX
    lats = {p.lat for p in points}
    lons = {p.lon for p in points}
    assert min(lats) == south and max(lats) == north
    assert min(lons) == west and max(lons) == east


def test_grid_size_and_unique_ids() -> None:
    points = qatar_grid(0.1)
    assert len(points) == 19 * 11
    assert len({p.id for p in points}) == len(points)


def test_grid_rejects_bad_step() -> None:
    with pytest.raises(ValueError):
        qatar_grid(0)


def test_chunked() -> None:
    points = qatar_grid(0.5)
    batches = chunked(points, 4)
    assert sum(len(b) for b in batches) == len(points)
    assert all(len(b) <= 4 for b in batches)
