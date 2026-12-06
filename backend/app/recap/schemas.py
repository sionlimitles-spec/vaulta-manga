"""Pydantic models for the Nano Recap pipeline."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator

HOST_BLOCKLIST = re.compile(
    r"^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|0\.0\.0\.0|::1|\[::1\])"
)


def validate_panel_url(value: str) -> str:
    parts = urlsplit(value)
    host = parts.hostname or ""
    if parts.scheme not in {"http", "https"} or not host:
        raise ValueError("Panel image URL must use HTTP or HTTPS and include a host")
    if parts.username or parts.password:
        raise ValueError("Panel image URL must not embed credentials")
    if host.lower().startswith(("localhost", "127.", "0.0.0.0", "[::1]", "::1")):  # noqa: S104
        raise ValueError("Panel image URL must not point to the local host")
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host) or ":" in host:
        raise ValueError("Panel image URL must use a domain name")
    return value


class CropBox(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def check_bounds(self) -> CropBox:
        if self.x + self.w > 1.0 + 1e-6 or self.y + self.h > 1.0 + 1e-6:
            raise ValueError("Crop box extends past the page bounds")
        return self


class PanelPlan(BaseModel):
    page_index: int = Field(ge=0)
    image_url: str
    image_headers: dict[str, str] = Field(default_factory=dict)
    crops: list[CropBox] = Field(min_length=1)

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, value: str) -> str:
        return validate_panel_url(value)

    @field_validator("image_headers")
    @classmethod
    def check_headers(cls, value: dict[str, str]) -> dict[str, str]:
        allowed = {"referer", "user-agent"}
        cleaned = {}
        for key, item in value.items():
            if key.lower() in allowed and item:
                cleaned[key.lower()] = item[:512]
        return cleaned


class OcrJobCreate(BaseModel):
    source_id: str = Field(min_length=1, max_length=64)
    chapter_id: str = Field(min_length=1, max_length=256)
    lang: Literal["id", "en"] = "id"
    manga_title: str = Field(default="", max_length=300)
    chapter_label: str = Field(default="", max_length=120)
    manga_url: str = ""
    direction: Literal["rtl", "ltr"] = "rtl"
    panels: list[PanelPlan] = Field(min_length=1)

    @model_validator(mode="after")
    def check_limits(self) -> OcrJobCreate:
        total = sum(len(panel.crops) for panel in self.panels)
        if total > self._max_panels():
            raise ValueError("Too many crop panels")
        return self

    def _max_panels(self) -> int:
        from app.config import get_settings

        return get_settings().recap_max_panels


class Segment(BaseModel):
    index: int = Field(ge=0)
    narration: str = Field(min_length=1, max_length=2000)
    panel: int = Field(ge=0)


class Attribution(BaseModel):
    source_name: str = Field(default="", max_length=120)
    source_url: str = ""
    manga_url: str = ""
    chapter_label: str = Field(default="", max_length=120)


class RenderJobCreate(BaseModel):
    ocr_job_id: str = Field(min_length=1)
    segments: list[Segment] = Field(min_length=1)
    voice_id: str = Field(min_length=1, max_length=128)
    manga_title: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def check_limits(self) -> RenderJobCreate:
        from app.config import get_settings

        if len(self.segments) > get_settings().recap_max_segments:
            raise ValueError("Too many segments")
        ordered = sorted(self.segments, key=lambda segment: segment.index)
        for position, segment in enumerate(ordered):
            if segment.index != position:
                raise ValueError("Segment indices must be consecutive starting at 0")
        return self


class ProgressUpdate(BaseModel):
    status: Literal["processing", "done", "failed"]
    progress: float | None = Field(default=None, ge=0.0, le=1.0)
    result: dict[str, Any] | None = None
    error: str | None = Field(default=None, max_length=2000)


class JobView(BaseModel):
    id: str
    kind: str
    status: str
    progress: float = 0.0
    source_id: str
    chapter_id: str = ""
    manga_title: str
    chapter_label: str
    direction: str
    voice_id: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
