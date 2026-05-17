"""Structural DOM hashing integrity tests.

Core assertion: evidence-bearing subtrees are hashed independently.
Dynamic page noise (CSRF tokens, social-proof counters, timestamps) must NOT
change the structural hash of price/conditions blocks.
When price truly changes, the hash MUST differ.
"""

from __future__ import annotations

import pytest

from shadowbuyer.rag.chunker import extract_subtree_hashes, _sha256


# ---------------------------------------------------------------------------
# Fixture: two renders of the same Booking hotel room, same price ¥888,
# but with different dynamic noise injected by the page.
# ---------------------------------------------------------------------------

_BASE_ROOM_BLOCK = """
<div data-testid="roomtype-name" class="hprt-roomtype-name">
  Deluxe Double Room with City View
</div>
"""

_BASE_PRICE_BLOCK = """
<div data-testid="price-and-discounts" class="hprt-price">
  <span class="prco-valign-middle-helper"></span>
  <strong class="prco-text-nowrap-helper">¥ 888</strong>
  <div class="prco-pris-taxes">Includes taxes and fees</div>
</div>
"""

_BASE_CONDITIONS_BLOCK = """
<div data-testid="conditions" class="hprt-policies">
  <div class="hp_rt_one_unit_desc">Free cancellation before 24 hours</div>
  <div class="hp_rt_one_unit_desc">No prepayment needed</div>
</div>
"""

def _build_page(
    price_inner: str = _BASE_PRICE_BLOCK,
    csrf_token: str = "static_token_42",
    social_proof_count: int = 5,
    render_timestamp: str = "2026-04-26T10:00:00Z",
    extra_body: str = "",
) -> str:
    """Assemble a minimal Booking-style room page with configurable dynamic noise."""
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta name="csrf-token" content="{csrf_token}">
</head>
<body>
  <!-- Dynamic noise: social proof counter, changes every few seconds -->
  <div class="bui-u-sr-only">{social_proof_count} people are looking at this right now</div>
  <!-- Dynamic noise: server-side render timestamp -->
  <span data-render-ts="{render_timestamp}"></span>
  <!-- Dynamic noise: session-specific nonce -->
  <input type="hidden" name="_nonce" value="{csrf_token}_session">

  {_BASE_ROOM_BLOCK}
  {price_inner}
  {_BASE_CONDITIONS_BLOCK}

  <!-- Dynamic noise: rotating ad banner, recommendation widget -->
  <div id="similar_hotels">
    <a href="/hotel/random_{csrf_token}">Similar hotel deal</a>
  </div>
  {extra_body}
</body>
</html>"""


# ---------------------------------------------------------------------------
# The critical "noise immunity" test
# ---------------------------------------------------------------------------

class TestNoiseImmunity:
    """Structural hash must be IDENTICAL for two renders that differ only in noise."""

    def test_same_price_different_csrf_produces_same_price_hash(self):
        html_a = _build_page(csrf_token="tok_aaa111", social_proof_count=3)
        html_b = _build_page(csrf_token="tok_zzz999", social_proof_count=17)

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        # Both must have extracted the price block
        assert hashes_a.price_block is not None, "price_block hash must not be None"
        assert hashes_b.price_block is not None, "price_block hash must not be None"

        assert hashes_a.price_block == hashes_b.price_block, (
            "FAIL: CSRF token change caused price hash to differ — "
            "structural hashing is leaking dynamic noise into evidence hash"
        )

    def test_same_price_different_social_proof_counter_produces_same_composite(self):
        html_a = _build_page(social_proof_count=1, render_timestamp="2026-04-26T10:00:00Z")
        html_b = _build_page(social_proof_count=99, render_timestamp="2026-04-26T10:04:58Z")

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        assert hashes_a.composite is not None
        assert hashes_b.composite is not None

        assert hashes_a.composite == hashes_b.composite, (
            "FAIL: social-proof counter or timestamp change mutated composite hash — "
            "naive whole-document hash is leaking into subtree path"
        )

    def test_same_price_different_ad_widget_produces_same_room_title_hash(self):
        html_a = _build_page(extra_body='<div id="ad">Book now! Save 10%</div>')
        html_b = _build_page(extra_body='<div id="ad">Limited offer! Last room</div>')

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        assert hashes_a.room_title_block == hashes_b.room_title_block, (
            "Ad widget content should not affect room title hash"
        )


# ---------------------------------------------------------------------------
# The critical "real disparity detection" test
# ---------------------------------------------------------------------------

class TestDisparityDetection:
    """When the price block truly changes, the hash MUST differ."""

    _PRICE_888 = """
    <div data-testid="price-and-discounts" class="hprt-price">
      <strong class="prco-text-nowrap-helper">¥ 888</strong>
      <div class="prco-pris-taxes">Includes taxes and fees</div>
    </div>
    """

    _PRICE_1288 = """
    <div data-testid="price-and-discounts" class="hprt-price">
      <strong class="prco-text-nowrap-helper">¥ 1,288</strong>
      <div class="prco-pris-taxes">Includes taxes and fees</div>
    </div>
    """

    _PRICE_888_USD = """
    <div data-testid="price-and-discounts" class="hprt-price">
      <strong class="prco-text-nowrap-helper">US$ 123</strong>
      <div class="prco-pris-taxes">Includes taxes and fees</div>
    </div>
    """

    def test_different_price_amounts_produce_different_hash(self):
        """¥888 vs ¥1,288 — structural hash must differ."""
        html_a = _build_page(price_inner=self._PRICE_888)
        html_b = _build_page(price_inner=self._PRICE_1288)

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        assert hashes_a.price_block is not None
        assert hashes_b.price_block is not None

        assert hashes_a.price_block != hashes_b.price_block, (
            "CRITICAL FAIL: different prices produced the same hash — "
            "disparity detection is broken"
        )

    def test_different_currencies_produce_different_hash(self):
        """¥888 vs US$123 — must produce different price block hash."""
        html_cny = _build_page(price_inner=self._PRICE_888)
        html_usd = _build_page(price_inner=self._PRICE_888_USD)

        hashes_cny = extract_subtree_hashes(html_cny)
        hashes_usd = extract_subtree_hashes(html_usd)

        assert hashes_cny.price_block != hashes_usd.price_block, (
            "CNY vs USD price must produce different hash"
        )

    def test_composite_changes_when_price_changes(self):
        """Composite hash reflects price change even if other blocks are identical."""
        html_a = _build_page(price_inner=self._PRICE_888, csrf_token="same_tok")
        html_b = _build_page(price_inner=self._PRICE_1288, csrf_token="same_tok")

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        assert hashes_a.composite != hashes_b.composite, (
            "Composite hash must differ when price block changes"
        )

    def test_price_change_does_not_affect_conditions_hash(self):
        """Conditions block hash must be stable when only price changes."""
        html_a = _build_page(price_inner=self._PRICE_888)
        html_b = _build_page(price_inner=self._PRICE_1288)

        hashes_a = extract_subtree_hashes(html_a)
        hashes_b = extract_subtree_hashes(html_b)

        assert hashes_a.conditions_block is not None
        assert hashes_a.conditions_block == hashes_b.conditions_block, (
            "Conditions block hash must NOT change when only the price changes — "
            "subtrees are not properly isolated"
        )


# ---------------------------------------------------------------------------
# Basic sanity checks
# ---------------------------------------------------------------------------

class TestBasicSanity:

    def test_search_result_card_selectors_supported(self):
        html = """
        <div data-testid="property-card">
          <a data-testid="title-link">
            <div data-testid="title">Hotel Example</div>
          </a>
          <span data-testid="price-and-discounted-price">US$ 150</span>
          <div data-testid="taxes-and-charges">Includes taxes and fees</div>
        </div>
        """
        result = extract_subtree_hashes(html)

        assert result.price_block is not None
        assert result.room_title_block is not None
        assert result.taxes_fees_block is not None
        assert result.composite is not None

    def test_extract_returns_model(self):
        html = "<html><body><div>Test</div></body></html>"
        result = extract_subtree_hashes(html)
        assert result is not None

    def test_empty_page_all_null(self):
        result = extract_subtree_hashes("<html><body></body></html>")
        assert result.price_block is None
        assert result.room_title_block is None
        assert result.conditions_block is None
        assert result.composite is None

    def test_sha256_deterministic(self):
        assert _sha256("hello") == _sha256("hello")
        assert _sha256("") == _sha256("")

    def test_sha256_differs_for_different_input(self):
        assert _sha256("¥888") != _sha256("¥1288")

    def test_composite_is_none_when_all_subtrees_missing(self):
        result = extract_subtree_hashes("<html><body><p>Nothing here</p></body></html>")
        assert result.composite is None
