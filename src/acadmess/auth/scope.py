"""Immutable authorization scope passed into retrieval, context, and MCP handlers."""

import uuid

from pydantic import BaseModel


class AccessScope(BaseModel):
    """Server-resolved authorization scope for a single request."""

    model_config = {"frozen": True}

    is_admin: bool = False
    user_id: uuid.UUID | None = None
    university: str | None = None
    program: str | None = None
    semester: int | None = None
    workspace_ids: frozenset[uuid.UUID] | None = None
    allowed_subject_ids: frozenset[uuid.UUID] | None = None
    allowed_document_ids: frozenset[uuid.UUID] | None = None
    include_unpublished: bool = False

    @classmethod
    def owner_unrestricted(cls) -> "AccessScope":
        """Full access for explicit local owner STDIO or admin contexts."""
        return cls(is_admin=True, allowed_subject_ids=None, include_unpublished=True)

    @classmethod
    def student(
        cls,
        *,
        user_id: uuid.UUID,
        university: str | None,
        program: str | None,
        semester: int | None,
        allowed_subject_ids: set[uuid.UUID] | frozenset[uuid.UUID],
        workspace_ids: set[uuid.UUID] | frozenset[uuid.UUID] | None = None,
        allowed_document_ids: set[uuid.UUID] | frozenset[uuid.UUID] | None = None,
    ) -> "AccessScope":
        """Strictly scoped access bound to a user's authorized subjects and workspaces."""
        return cls(
            is_admin=False,
            user_id=user_id,
            university=university,
            program=program,
            semester=semester,
            workspace_ids=frozenset(workspace_ids) if workspace_ids is not None else None,
            allowed_subject_ids=frozenset(allowed_subject_ids),
            allowed_document_ids=(
                frozenset(allowed_document_ids) if allowed_document_ids is not None else None
            ),
            include_unpublished=False,
        )

    def allows_subject(self, subject_id: uuid.UUID) -> bool:
        """Return True if this scope permits access to ``subject_id``."""
        if self.is_admin and self.allowed_subject_ids is None:
            return True
        if self.allowed_subject_ids is None:
            return False
        return subject_id in self.allowed_subject_ids

    def allows_document(self, document_id: uuid.UUID) -> bool:
        """Return True if this scope permits access to ``document_id``."""
        if self.is_admin and self.allowed_document_ids is None:
            return True
        if self.allowed_document_ids is None:
            return True
        return document_id in self.allowed_document_ids
