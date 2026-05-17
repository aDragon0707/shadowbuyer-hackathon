"""Retriever — dedup and group captures before LLM extraction."""

from __future__ import annotations

from collections import defaultdict

from shadowbuyer.models.capture import RawCapture


def group_by_composite_hash(
    captures: list[RawCapture],
) -> dict[str | None, list[RawCapture]]:
    """Group captures by DOM composite hash.

    Captures with the same composite hash share an identical evidence subtree,
    so only one representative needs LLM extraction; the result is reused.
    Captures with hash=None are each treated as unique (safe fallback).
    """
    groups: dict[str | None, list[RawCapture]] = defaultdict(list)
    _none_counter = 0
    for cap in captures:
        key = cap.dom_subtree_hashes.composite
        if key is None:
            # Give each None-hash capture a unique sentinel so it's not merged
            groups[f"__no_hash_{_none_counter}__"].append(cap)
            _none_counter += 1
        else:
            groups[key].append(cap)
    return dict(groups)


def pick_representative(group: list[RawCapture]) -> RawCapture:
    """Pick the representative capture from a dedup group."""
    # Prefer SUCCESS status; fall back to first
    for cap in group:
        from shadowbuyer.models.capture import CaptureStatus
        if cap.status == CaptureStatus.SUCCESS:
            return cap
    return group[0]
