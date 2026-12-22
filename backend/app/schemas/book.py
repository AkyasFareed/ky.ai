"""Pydantic schemas for book metadata and Living References page anchor validation."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CoordinateSystem, Madhhab, VerificationStatus


class BookCreate(BaseModel):
    """Payload to register a canonical book linked to an existing source."""

    source_id: uuid.UUID
    title_arabic: str = Field(..., min_length=1, max_length=500)
    title_latin: str = Field(..., min_length=1, max_length=500)
    author_arabic: str | None = Field(default=None, max_length=255)
    author_latin: str = Field(..., min_length=1, max_length=255)
    madhhab: Madhhab | None = None
    original_language: str = Field(default="ar", min_length=2, max_length=16)
    description: str | None = Field(default=None, max_length=4000)
    verification_status: VerificationStatus = VerificationStatus.PENDING

    @field_validator("title_arabic", "title_latin", "author_latin")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned


class BookPublicRead(BaseModel):
    """Public-safe representation of a verified book from an approved, verified source."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    title_arabic: str
    title_latin: str
    author_arabic: str | None
    author_latin: str
    madhhab: Madhhab | None
    original_language: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class BookPublicListResponse(BaseModel):
    """Paginated list of public-safe books."""

    items: list[BookPublicRead]
    total: int
    limit: int
    offset: int


class BookRead(BaseModel):
    """Full administrative representation of a book metadata record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    title_arabic: str
    title_latin: str
    author_arabic: str | None
    author_latin: str
    madhhab: Madhhab | None
    original_language: str
    description: str | None
    verification_status: VerificationStatus
    created_at: datetime
    updated_at: datetime


class BookListResponse(BaseModel):
    """Paginated list of books."""

    items: list[BookRead]
    total: int
    limit: int
    offset: int


class PageAnchorInput(BaseModel):
    """Validated visual bounding box / polygon anchor for Living References."""

    page_id: uuid.UUID
    passage_id: uuid.UUID
    coordinate_system: CoordinateSystem = CoordinateSystem.NORMALIZED_0_1
    x: float = Field(..., ge=0.0)
    y: float = Field(..., ge=0.0)
    width: float = Field(..., gt=0.0)
    height: float = Field(..., gt=0.0)
    polygon_coordinates: list[list[float]] | None = None
    verification_status: VerificationStatus = VerificationStatus.PENDING

    @model_validator(mode="after")
    def validate_coordinate_bounds(self) -> "PageAnchorInput":
        if self.coordinate_system == CoordinateSystem.NORMALIZED_0_1 and (
            self.x > 1.0
            or self.y > 1.0
            or self.width > 1.0
            or self.height > 1.0
            or (self.x + self.width) > 1.0
            or (self.y + self.height) > 1.0
        ):
            raise ValueError(
                "Normalized coordinates must lie within [0, 1] with x+width <= 1 and y+height <= 1."
            )

        if self.polygon_coordinates is not None:
            if len(self.polygon_coordinates) < 3:
                raise ValueError("polygon_coordinates must contain at least 3 [x, y] points.")
            for point in self.polygon_coordinates:
                if len(point) != 2:
                    raise ValueError("Each polygon point must be a [x, y] pair.")
                px, py = point
                if px < 0.0 or py < 0.0:
                    raise ValueError("Polygon coordinates must be non-negative.")
                if self.coordinate_system == CoordinateSystem.NORMALIZED_0_1 and (
                    px > 1.0 or py > 1.0
                ):
                    raise ValueError("Normalized polygon coordinates must be within [0, 1].")

        return self
