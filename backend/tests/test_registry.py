import pytest

from app.sources.exceptions import SourceNotFound
from app.sources.registry import SourceRegistry
from tests.helpers import StubAdapter


async def test_registry_lookup_order_and_close() -> None:
    primary = StubAdapter("primary")
    secondary = StubAdapter("secondary")
    registry = SourceRegistry([primary, secondary])
    assert registry.get("primary") is primary
    assert len(registry) == 2
    assert registry.in_fallback_order("secondary", ["primary", "secondary"]) == [
        secondary,
        primary,
    ]
    await registry.close()
    assert primary.closed is True
    assert secondary.closed is True


def test_registry_rejects_duplicate_ids() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        SourceRegistry([StubAdapter("same"), StubAdapter("same")])


def test_registry_unknown_source_is_404() -> None:
    with pytest.raises(SourceNotFound) as caught:
        SourceRegistry([]).get("missing")
    assert caught.value.status_code == 404
