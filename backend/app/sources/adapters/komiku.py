from pathlib import Path

from app.sources.adapters.html import HtmlSourceAdapter
from app.sources.http import SourceHttpClient


class KomikuAdapter(HtmlSourceAdapter):
    id = "komiku"
    name = "Komiku"

    def __init__(self, base_url: str, http: SourceHttpClient, rate: float) -> None:
        super().__init__(
            base_url,
            http,
            rate,
            Path(__file__).parent.parent / "selectors" / "komiku.yaml",
        )
