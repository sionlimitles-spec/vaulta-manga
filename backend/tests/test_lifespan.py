import httpx
from redis.asyncio import Redis

from app.config import Settings
from app.main import create_app


async def test_lifespan_builds_and_closes_all_source_resources(
    settings: Settings, fake_redis: Redis
) -> None:
    settings = settings.model_copy(update={"westmanga_base_url": ""})
    async with httpx.AsyncClient() as client:
        app = create_app(settings, redis_client=fake_redis, http_client=client)
        assert not hasattr(app.state, "service")
        async with app.router.lifespan_context(app):
            assert len(app.state.registry) == 5
            assert app.state.http_client is client
            assert app.state.settings is settings
            service = app.state.service
            infos = await service.list_sources()
            assert {item.id for item in infos} == {
                "mangadex",
                "nyora",
                "consumet",
                "komiku",
                "westmanga",
            }
            disabled = {item.id for item in infos if not item.enabled}
            assert {"nyora", "consumet", "westmanga"}.issubset(disabled)
        assert not client.is_closed


async def test_westmanga_empty_url_is_registered_but_disabled(
    settings: Settings, fake_redis: Redis
) -> None:
    settings = settings.model_copy(update={"westmanga_base_url": ""})
    async with httpx.AsyncClient() as client:
        app = create_app(settings, redis_client=fake_redis, http_client=client)
        async with app.router.lifespan_context(app):
            westmanga = app.state.registry.get("westmanga")
            assert westmanga.configured is False
