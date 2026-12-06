from app.sources.adapter import SourceAdapter
from app.sources.exceptions import SourceError
from app.sources.registry import SourceRegistry


class FallbackPolicy:
    def __init__(self, chain: list[str]) -> None:
        self.chain = chain

    def candidates(self, registry: SourceRegistry, requested: str) -> list[SourceAdapter]:
        registry.get(requested)
        return registry.in_fallback_order(requested, self.chain)

    @staticmethod
    def should_fallback(error: SourceError) -> bool:
        return error.status_code in {429, 500, 502, 503, 504}
