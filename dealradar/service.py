from __future__ import annotations

from collections.abc import Iterable

from .database import PriceDatabase
from .models import DealSignal, PriceObservation, ScanResult
from .scoring import DealScorer


class DealRadar:
    def __init__(self, database: PriceDatabase, scorer: DealScorer | None = None) -> None:
        self.database = database
        self.scorer = scorer or DealScorer()

    def observe(self, observation: PriceObservation) -> ScanResult:
        signal = self.evaluate(observation)
        self.database.record(observation)
        return ScanResult(observation=observation, signal=signal)

    def observe_many(self, observations: Iterable[PriceObservation]) -> list[ScanResult]:
        return [self.observe(observation) for observation in observations]

    def evaluate(self, observation: PriceObservation) -> DealSignal:
        return self.scorer.score(
            observation,
            history_prices=self.database.history_prices(observation),
            comparison_prices=self.database.comparison_prices(observation),
            sibling_prices=self.database.sibling_prices(observation),
        )

    def current_deals(
        self,
        *,
        minimum_score: int = 40,
        online_only: bool = False,
        minimum_discount_percent: int | None = None,
    ) -> list[DealSignal]:
        signals = [self.evaluate(observation) for observation in self.database.latest_observations()]
        return sorted(
            (
                signal
                for signal in signals
                if signal.score >= minimum_score
                and (not online_only or signal.observation.online_available is not False)
                and (
                    minimum_discount_percent is None
                    or (
                        signal.observation.advertised_discount_percent is not None
                        and signal.observation.advertised_discount_percent
                        >= minimum_discount_percent
                    )
                )
            ),
            key=lambda signal: (
                signal.observation.advertised_discount_percent or 0,
                signal.score,
                signal.observation.online_available is True,
                signal.confidence,
            ),
            reverse=True,
        )
