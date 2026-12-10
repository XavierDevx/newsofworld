from datetime import datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 384


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSON().with_variant(JSONB(), "postgresql")
    }


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    feed_url: Mapped[str] = mapped_column(Text)
    access_policy: Mapped[str] = mapped_column(
        String(32), default="link_only", server_default="link_only"
    )
    country: Mapped[str | None] = mapped_column(String(8), nullable=True)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Task 27: id of the outlet's main feed (None = this feed is its own outlet)
    outlet: Mapped[str | None] = mapped_column(String(64), nullable=True)
    etag: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_modified: Mapped[str | None] = mapped_column(Text, nullable=True)
    failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RawItem(Base):
    __tablename__ = "raw_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    guid: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]]
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Story(Base):
    __tablename__ = "stories"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    primary_article_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    centroid: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    article_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    # section filter (Task 13): nearest topic to the centroid, None = no topic. Set by the worker.
    topic: Mapped[str | None] = mapped_column(String(16), nullable=True)
    topic_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # True when the story reads as Chilean news (not as news from abroad): the Chile section needs it
    chile: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class Article(Base):
    __tablename__ = "articles"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    canonical_url: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lang: Mapped[str | None] = mapped_column(String(8), nullable=True)
    extract: Mapped[str] = mapped_column(String(300), default="", server_default="")
    agency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    syndication_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    story_id: Mapped[int | None] = mapped_column(
        ForeignKey("stories.id"), nullable=True, index=True
    )


class StorySummary(Base):
    __tablename__ = "story_summaries"
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    summary_json: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeletedUrl(Base):
    """Tombstone (Task 27): the hash of the canonical URL of an article retention deleted, so a
    feed that still lists an undated item cannot bring it back as fresh news."""

    __tablename__ = "deleted_urls"
    url_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
