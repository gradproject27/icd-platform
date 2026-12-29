"""The audit hash chain (migration 0013): one row per audit record, in the order they were chained.

The hashes live beside audit_records and not in it, so records written before the chain existed
could be chained without changing them. Both tables refuse UPDATE, DELETE and TRUNCATE.
"""

from sqlalchemy import BigInteger, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AuditChainRow(Base):
    __tablename__ = "audit_chain"

    position: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    seq: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("audit_records.seq", name="audit_chain_record"), unique=True
    )
    previous_hash: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    # Chained by the migration, not when it was written: tampering before that is not detectable.
    backfilled: Mapped[bool] = mapped_column(Boolean)
