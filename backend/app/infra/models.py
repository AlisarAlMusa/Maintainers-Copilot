from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi_users.db import SQLAlchemyBaseUserTableUUID
from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class UserModel(SQLAlchemyBaseUserTableUUID, Base):
    __tablename__ = "user"

    role: Mapped[str] = mapped_column(String(32), nullable=False, default="maintainer")
    conversations: Mapped[list[ConversationModel]] = relationship(
        "ConversationModel", back_populates="owner", cascade="all, delete-orphan"
    )
    memories: Mapped[list[MemoryModel]] = relationship(
        "MemoryModel", back_populates="owner", cascade="all, delete-orphan"
    )


class ConversationModel(Base):
    __tablename__ = "conversation"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    owner: Mapped[UserModel] = relationship("UserModel", back_populates="conversations")
    messages: Mapped[list[MessageModel]] = relationship(
        "MessageModel", back_populates="conversation", cascade="all, delete-orphan",
        order_by="MessageModel.created_at",
    )


class MessageModel(Base):
    __tablename__ = "message"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    tool_calls: Mapped[Any | None] = mapped_column(JSONB(), nullable=True)
    tool_call_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    conversation: Mapped[ConversationModel] = relationship("ConversationModel", back_populates="messages")


class MemoryModel(Base):
    __tablename__ = "memory"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    memory_type: Mapped[str] = mapped_column(String(32), nullable=False, default="semantic")
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    # embedding stored as text in ORM; raw SQL queries handle vector(1536) operations
    embedding: Mapped[str | None] = mapped_column(Text(), nullable=True)
    source_conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped[UserModel] = relationship("UserModel", back_populates="memories")


class EvalRunModel(Base):
    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    golden_set_size: Mapped[int] = mapped_column(nullable=False)
    metrics: Mapped[Any] = mapped_column(JSONB(), nullable=False, default=dict)

    results: Mapped[list[EvalResultModel]] = relationship(
        "EvalResultModel", back_populates="run", cascade="all, delete-orphan"
    )


class EvalResultModel(Base):
    __tablename__ = "eval_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    query_id: Mapped[int] = mapped_column(nullable=False)
    query: Mapped[str] = mapped_column(Text(), nullable=False)
    rewritten_query: Mapped[str | None] = mapped_column(Text(), nullable=True)
    retrieved_chunks: Mapped[Any] = mapped_column(JSONB(), nullable=False, default=list)
    generated_answer: Mapped[str] = mapped_column(Text(), nullable=False)
    reference_answer: Mapped[str | None] = mapped_column(Text(), nullable=True)
    reference_issue_number: Mapped[int | None] = mapped_column(nullable=True)
    scores: Mapped[Any] = mapped_column(JSONB(), nullable=False, default=dict)

    run: Mapped[EvalRunModel] = relationship("EvalRunModel", back_populates="results")


class WidgetModel(Base):
    __tablename__ = "widget"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    public_widget_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    greeting: Mapped[str | None] = mapped_column(Text(), nullable=True)
    theme_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#2F81F7")
    position: Mapped[str] = mapped_column(String(16), nullable=False, default="bottom-right")
    allowed_origins: Mapped[Any] = mapped_column(JSONB(), nullable=False, default=list)
    enabled_tools: Mapped[Any] = mapped_column(JSONB(), nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
