from __future__ import annotations

from typing import Protocol

from ..models import PriceObservation


class Collector(Protocol):
    def collect(self) -> list[PriceObservation]: ...

