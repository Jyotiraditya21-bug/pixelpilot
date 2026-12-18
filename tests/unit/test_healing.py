import io
from pathlib import Path

import pytest
from PIL import Image

from pixelpilot.healing.cache import HealingCache
from pixelpilot.healing.fingerprint import (
    Fingerprint,
    average_hash,
    fingerprint_element,
    hamming_distance,
)
from pixelpilot.healing.strategies import fingerprint_similarity
from pixelpilot.models import BBox, ElementSnapshot


def _fingerprint(text: str = "buy") -> Fingerprint:
    return Fingerprint(tag="button", role="button", text=text, region_hash="abc", phash="0" * 16)


def _png_bytes(width: int = 40, height: int = 40, color: str = "navy") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_average_hash_and_hamming_distance() -> None:
    white = average_hash(Image.new("RGB", (20, 20), "white"))
    black = average_hash(Image.new("RGB", (20, 20), "black"))
    assert len(white) == 16
    assert hamming_distance(white, white) == 0
    assert hamming_distance(white, black) == 0


def test_similarity_prefers_matching_semantics() -> None:
    assert fingerprint_similarity(_fingerprint(), _fingerprint()) == pytest.approx(1.0)
    assert fingerprint_similarity(_fingerprint(), _fingerprint("unrelated field")) < 1.0


def test_sqlite_cache_is_keyed_by_site_and_intent(tmp_path: Path) -> None:
    cache = HealingCache(tmp_path / "healing.db")
    cache.put("shop.example", "buy mug", "button.cached", _fingerprint())
    entry = cache.get("shop.example", "buy mug")
    assert entry is not None
    assert entry.locator == "button.cached"
    assert cache.get("other.example", "buy mug") is None


def test_fingerprint_element_normalizes_text_and_validates_viewport() -> None:
    element = ElementSnapshot(
        tag="button",
        role="button",
        text="  Buy   Now \n ",
        bbox=BBox(x=10, y=10, width=20, height=20),
    )
    fp = fingerprint_element(_png_bytes(), element, viewport_width=40, viewport_height=40)
    assert fp.tag == "button"
    assert fp.role == "button"
    assert fp.text == "buy now"
    assert len(fp.region_hash) == 16
    assert len(fp.phash) == 16

    out_of_bounds = ElementSnapshot(tag="div", bbox=BBox(x=200, y=200, width=10, height=10))
    fallback_fp = fingerprint_element(_png_bytes(), out_of_bounds, 40, 40)
    assert len(fallback_fp.region_hash) == 16

    for bad_w, bad_h in [(0, 40), (40, 0), (-10, 40), (40, -1)]:
        with pytest.raises(ValueError, match="viewport dimensions must be positive"):
            fingerprint_element(_png_bytes(), element, bad_w, bad_h)
