from pathlib import Path

from app.sources.adapters.html import HtmlSourceAdapter
from app.sources.http import SourceHttpClient


class WestMangaAdapter(HtmlSourceAdapter):
    id = "westmanga"
    name = "WestManga"

    def __init__(self, base_url: str, http: SourceHttpClient, rate: float) -> None:
        super().__init__(
            base_url,
            http,
            rate,
            Path(__file__).parent.parent / "selectors" / "westmanga.yaml",
        )
