"""Secret-safe readiness check for optional screenshot AI reviewer."""

from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.config import get_settings


def main() -> None:
    settings = get_settings()
    enabled = bool(settings.screenshot_ai_enabled)
    provider = settings.screenshot_ai_provider.strip() or "disabled"
    model = settings.screenshot_ai_model.strip()
    base_url = settings.screenshot_ai_base_url.strip()
    api_key = settings.screenshot_ai_api_key.strip()
    payload = {
        "screenshot_ai_enabled": enabled,
        "provider": provider,
        "model_present": bool(model),
        "model_length": len(model),
        "base_url_present": bool(base_url),
        "base_url_length": len(base_url),
        "api_key_present": bool(api_key),
        "api_key_length": len(api_key),
        "ready": enabled and provider != "disabled" and bool(model) and bool(api_key),
        "safe_note": (
            "Values are intentionally redacted. This checker only reports "
            "presence and lengths for the optional screenshot AI reviewer."
        ),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
