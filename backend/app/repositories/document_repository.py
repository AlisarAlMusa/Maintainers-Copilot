from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.rag import DocumentRecord, SourceType


async def upsert_document(
    conn: AsyncConnection,
    source_type: SourceType,
    source_url: str,
    repo: str,
    title: str,
    metadata: dict,
) -> int:
    """Insert or update a document. Returns the document id."""
    result = await conn.execute(
        text(
            """
            INSERT INTO documents (source_type, source_url, repo, title, metadata)
            VALUES (:source_type, :source_url, :repo, :title, :metadata::jsonb)
            ON CONFLICT (source_url) DO UPDATE
                SET title    = EXCLUDED.title,
                    metadata = EXCLUDED.metadata
            RETURNING id
            """
        ),
        {
            "source_type": source_type,
            "source_url": source_url,
            "repo": repo,
            "title": title,
            "metadata": __import__("json").dumps(metadata),
        },
    )
    row = result.fetchone()
    assert row is not None
    return int(row[0])


async def get_document_by_url(
    conn: AsyncConnection, source_url: str
) -> DocumentRecord | None:
    result = await conn.execute(
        text(
            "SELECT id, source_type, source_url, repo, title, metadata "
            "FROM documents WHERE source_url = :url"
        ),
        {"url": source_url},
    )
    row = result.fetchone()
    if row is None:
        return None
    return DocumentRecord(
        id=row[0],
        source_type=row[1],
        source_url=row[2],
        repo=row[3],
        title=row[4],
        metadata=row[5] or {},
    )
