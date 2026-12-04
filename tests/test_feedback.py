import pytest
from PIL import Image


def test_observations_and_candidates_do_not_call_highlights_defects():
    from aseprite_mcp.feedback import analyze, detect

    image = Image.new("RGBA", (8, 8))
    for y in range(2, 6):
        for x in range(2, 6):
            image.putpixel((x, y), (80, 80, 80, 255))
    image.putpixel((3, 3), (255, 255, 255, 255))  # deliberate highlight inside silhouette
    image.putpixel((0, 0), (80, 80, 80, 255))  # disconnected stray fixture
    image.putpixel((7, 7), (255, 0, 255, 0))  # invisible RGB must not count
    observed = analyze(image)
    assert observed["silhouette"]["pixels"] == 17
    assert observed["components"]["count"] == 2
    assert observed["clusters"]["count"] == 3
    report = detect(image)
    assert report["automatic_correction"] is False
    assert any(
        c["kind"] == "disconnected_component" and c["bounds"] == [0, 0, 1, 1]
        for c in report["candidates"]
    )
    assert any(
        c["kind"] == "small_color_cluster"
        and c["bounds"] == [3, 3, 4, 4]
        and "highlight" in c["caveat"]
        for c in report["candidates"]
    )
    assert all(c["classification"] == "heuristic_candidate" for c in report["candidates"])


def test_banding_fixture_and_budgets():
    from aseprite_mcp.feedback import analyze, detect

    image = Image.new("RGBA", (8, 3))
    for y, start in enumerate((0, 1, 2)):
        for x in range(start, start + 4):
            image.putpixel((x, y), (255, 0, 0, 255) if x < start + 2 else (0, 255, 0, 255))
    assert any(c["kind"] == "aligned_color_boundaries" for c in detect(image)["candidates"])
    empty = analyze(Image.new("RGBA", (2, 2)))
    assert empty["silhouette"]["bounds"] is None and empty["components"]["count"] == 0
    with pytest.raises(ValueError):
        analyze(Image.new("RGBA", (513, 512)))
    with pytest.raises(ValueError):
        analyze(image, alpha_threshold=0)


def test_backgrounds_and_diff_different_sizes():
    from aseprite_mcp.feedback import decorate, image_diff

    image = Image.new("RGBA", (1, 1), (255, 0, 0, 128))
    assert decorate(image, "alpha", 1).getpixel((0, 0)) == (255, 0, 0, 128)
    assert decorate(image, "checker", 2).size == (2, 2)
    assert decorate(image, "contrast", 1).getpixel((0, 0))[3] == 255
    overlay, stats = image_diff(
        Image.new("RGBA", (1, 1)), Image.new("RGBA", (2, 1), (0, 0, 255, 255))
    )
    assert overlay.size == (2, 1) and stats["changed_pixels"] == 2
