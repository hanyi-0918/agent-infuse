import pytest

from cropping import COVER, PORTRAIT, crop_box, pick, shift_faces, union


def test_portrait_from_top():
    assert crop_box(800, 1200, COVER) == (0, 0, 800, 450)


def test_landscape_centered():
    assert crop_box(1600, 900, PORTRAIT) == (500, 0, 1100, 900)


@pytest.mark.parametrize("x,left", [(0, 0), (1550, 1000)])
def test_clamp(x, left):
    assert crop_box(1600, 900, PORTRAIT, (x, 50, 50, 50)) == (left, 0, left + 600, 900)


def test_hair_room():
    assert crop_box(400, 900, 1, (100, 300, 150, 200)) == (0, 180, 400, 580)


def test_large_face():
    # 留足头发时上边界为 60，露出嘴时为 240，折中取 150。
    assert crop_box(400, 900, 1, (0, 300, 400, 400)) == (0, 150, 400, 550)


@pytest.mark.parametrize("ratio", [COVER, PORTRAIT, 1.37])
def test_ratio(ratio):
    l, t, r, b = crop_box(997, 1021, ratio, (910, 920, 80, 100))
    assert 0 <= l < r <= 997 and 0 <= t < b <= 1021
    assert (r - l) / (b - t) == pytest.approx(ratio, abs=0.003)


FACES = [(80, 10, 5, 25), (5, 15, 10, 10), (40, 25, 20, 20)]


def test_union():
    assert union([]) is None
    assert union(FACES) == (5, 10, 80, 35, 25)


@pytest.mark.parametrize("how,index", [("auto", 2), ("left", 1), ("right", 0), ("1", 2)])
def test_pick(how, index):
    assert pick(FACES, how) == FACES[index]
    assert pick([], how) is None


def test_shift():
    assert shift_faces(FACES, (5, 10, 90, 55)) == [
        (75, 0, 5, 25), (0, 5, 10, 10), (35, 15, 20, 20)
    ]


@pytest.mark.parametrize("width,height", [(0, 100), (100, -1)])
def test_invalid_size(width, height):
    with pytest.raises(ValueError):
        crop_box(width, height, COVER)
