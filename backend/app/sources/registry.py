from collections.abc import Iterator

from app.sources.adapter import SourceAdapter
from app.sources.exceptions import SourceNotFound


class SourceRegistry:
    def __init__(self, adapters: list[SourceAdapter]) -> None:
        self._adapters = {adapter.id: adapter for adapter in adapters}
        if len(self._adapters) != len(adapters):
            raise ValueError("Duplicate source adapter id")

    def get(self, source_id: str) -> SourceAdapter:
        try:
            return self._adapters[source_id]
        except KeyError as exc:
            raise SourceNotFound(f"Unknown source: {source_id}", source=source_id) from exc

    def in_fallback_order(self, requested: str, chain: list[str]) -> list[SourceAdapter]:
        ordered_ids = list(dict.fromkeys([requested, *chain]))
        return [self._adapters[item] for item in ordered_ids if item in self._adapters]

    def __iter__(self) -> Iterator[SourceAdapter]:
        return iter(self._adapters.values())

    def __len__(self) -> int:
        return len(self._adapters)

    async def close(self) -> None:
        for adapter in self._adapters.values():
            await adapter.close()
