from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProductTrackerSettings:
    market_zip: str = "79938"
    online_only: bool = True
    minimum_score: int = 40
    minimum_discount_percent: int = 50

    @classmethod
    def load(cls, path: str | Path = "product-tracker.json") -> "ProductTrackerSettings":
        config_path = Path(path)
        if not config_path.exists():
            return cls()
        data = json.loads(config_path.read_text(encoding="utf-8"))
        return cls(
            market_zip=str(data.get("market_zip", "79938")),
            online_only=bool(data.get("online_only", True)),
            minimum_score=int(data.get("minimum_score", 40)),
            minimum_discount_percent=int(data.get("minimum_discount_percent", 50)),
        )
