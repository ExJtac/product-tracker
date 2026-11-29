from __future__ import annotations

import json
import os
from pathlib import Path


class LocalSecrets:
    """Small local-only credential store used by the dashboard."""

    def __init__(self, path: str | Path = ".dealradar-secrets.json") -> None:
        self.path = Path(path)

    def get(self, name: str) -> str | None:
        value = self._read().get(name)
        return str(value) if value else None

    def set(self, name: str, value: str) -> None:
        cleaned = value.strip()
        if len(cleaned) < 8 or len(cleaned) > 300 or any(char.isspace() for char in cleaned):
            raise ValueError("The API key does not look valid")
        data = self._read()
        data[name] = cleaned
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.chmod(self.path, 0o600)

    def _read(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("The local secrets file could not be read") from error
        return data if isinstance(data, dict) else {}
