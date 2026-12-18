"""Service layer for Personal-Account native Study Groups (no workspace switching)."""

import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from acadmess.config import Settings, get_settings
from acadmess.db.models import (
    Document,
    StudyGroup,
    StudyGroupInvite,
    StudyGroupItem,
    StudyGroupJoinRequest,
    StudyGroupMember,
    User,
    Workspace,
    WorkspaceMembership,
)


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return cleaned[:96] or f"group-{secrets.token_hex(3)}"


class StudyGroupService:
    """Manages Study Groups inside users' Personal Accounts."""

    def _unique_slug(self, session: Session, raw: str) -> str:
        base = _slugify(raw)
        candidate = base
        suffix = 2
        while session.scalar(select(StudyGroup).where(StudyGroup.slug == candidate)) is not None:
            candidate = f"{base[:88]}-{suffix}"
            suffix += 1
        return candidate

    def create_group(
        self,
        session: Session,
        *,
        name: str,
        owner: User,
        is_discoverable: bool = True,
        is_public: bool = False,
        require_publish_approval: bool = False,
        settings: Settings | None = None,
    ) -> tuple[StudyGroup, StudyGroupInvite]:
        cleaned = name.strip()
        if len(cleaned) < 2:
            raise ValueError("Group name must be at least 2 characters.")
        cfg = settings or get_settings()
        owned = list(
            session.scalars(
                select(StudyGroup).where(
                    StudyGroup.owner_user_id == owner.id,
                    StudyGroup.is_active.is_(True),
                )
            ).all()
        )
        if len(owned) >= cfg.max_groups_per_user:
            raise ValueError(
                f"You can create up to {cfg.max_groups_per_user} active study groups."
            )

        group = StudyGroup(
            slug=self._unique_slug(session, cleaned),
            name=cleaned,
            owner_user_id=owner.id,
            is_discoverable=is_discoverable,
            is_public=is_public,
            require_publish_approval=require_publish_approval,
            is_active=True,
        )
        session.add(group)
        session.flush()

        member = StudyGroupMember(
            group_id=group.id,
            user_id=owner.id,
            role="owner",
        )
        session.add(member)
        session.flush()

        invite = self.get_or_rotate_invite(
            session,
            group_id=group.id,
            actor_user_id=owner.id,
            force_refresh=True,
            settings=cfg,
        )
        return group, invite

    def list_user_groups(
        self, session: Session, user_id: uuid.UUID
    ) -> list[tuple[StudyGroup, StudyGroupMember]]:
        if not hasattr(session, "execute"):
            return []
        res = session.execute(
            select(StudyGroup, StudyGroupMember)
            .join(StudyGroupMember, StudyGroupMember.group_id == StudyGroup.id)
            .where(
                StudyGroupMember.user_id == user_id,
                StudyGroup.is_active.is_(True),
            )
            .order_by(StudyGroup.name)
        )
        if res is None:
            return []
        return [(g, m) for g, m in res.all()]

    def get_group_and_member(
        self, session: Session, *, group_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[StudyGroup | None, StudyGroupMember | None]:
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == group_id))
        if group is None or not group.is_active:
            return None, None
        mem = session.scalar(
            select(StudyGroupMember).where(
                StudyGroupMember.group_id == group_id,
                StudyGroupMember.user_id == user_id,
            )
        )
        return group, mem

    def get_or_rotate_invite(
        self,
        session: Session,
        *,
        group_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
        force_refresh: bool = False,
        settings: Settings | None = None,
    ) -> StudyGroupInvite:
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == group_id))
        if group is None or not group.is_active:
            raise ValueError("Study group not found.")

        now = datetime.now(UTC)
        active = list(
            session.scalars(
                select(StudyGroupInvite)
                .where(
                    StudyGroupInvite.group_id == group.id,
                    StudyGroupInvite.is_active.is_(True),
                )
                .order_by(StudyGroupInvite.created_at.desc())
            ).all()
        )
        if not force_refresh and active:
            latest = active[0]
            exp = (
                latest.expires_at.replace(tzinfo=UTC)
                if latest.expires_at.tzinfo is None
                else latest.expires_at
            )
            if exp > now:
                return latest

        for old in active:
            old.is_active = False

        cfg = settings or get_settings()
        ttl_hours = max(1, cfg.group_invite_ttl_hours)
        invite = StudyGroupInvite(
            group_id=group.id,
            code=f"GRP-{secrets.token_hex(16).upper()}",
            expires_at=now + timedelta(hours=ttl_hours),
            used_count=0,
            is_active=True,
            created_by_user_id=actor_user_id,
        )
        session.add(invite)
        session.flush()
        return invite

    def join_by_code(
        self, session: Session, *, code: str, user: User
    ) -> tuple[StudyGroup, StudyGroupMember]:
        cleaned = code.strip().upper()
        inv = session.scalar(
            select(StudyGroupInvite)
            .where(StudyGroupInvite.code == cleaned)
            .with_for_update()
        )
        if inv is None or not inv.is_active:
            raise ValueError("Group invite code is invalid or inactive.")
        now = datetime.now(UTC)
        exp = (
            inv.expires_at.replace(tzinfo=UTC)
            if inv.expires_at.tzinfo is None
            else inv.expires_at
        )
        if exp <= now:
            raise ValueError(
                "This group invite code has expired — ask a group member for today's code."
            )
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == inv.group_id))
        if group is None or not group.is_active:
            raise ValueError("Target study group is inactive.")
        inv.used_count += 1
        mem = self._ensure_member(session, group_id=group.id, user_id=user.id, role="member")
        return group, mem

    def _ensure_member(
        self, session: Session, *, group_id: uuid.UUID, user_id: uuid.UUID, role: str = "member"
    ) -> StudyGroupMember:
        existing = session.scalar(
            select(StudyGroupMember).where(
                StudyGroupMember.group_id == group_id,
                StudyGroupMember.user_id == user_id,
            )
        )
        if existing is not None:
            return existing
        mem = StudyGroupMember(group_id=group_id, user_id=user_id, role=role)
        session.add(mem)
        session.flush()
        return mem

    def search_groups(
        self, session: Session, *, query: str, user_id: uuid.UUID, limit: int = 20
    ) -> list[dict[str, object]]:
        q = query.strip().lower()
        groups = list(
            session.scalars(
                select(StudyGroup)
                .where(StudyGroup.is_active.is_(True), StudyGroup.is_discoverable.is_(True))
                .order_by(StudyGroup.created_at.desc())
            ).all()
        )
        if q:
            groups = [g for g in groups if q in g.name.lower() or q in g.slug.lower()]
        groups = groups[:limit]

        my_group_ids = {g.id for g, _m in self.list_user_groups(session, user_id)}
        pending_ids = {
            r.group_id
            for r in session.scalars(
                select(StudyGroupJoinRequest).where(
                    StudyGroupJoinRequest.user_id == user_id,
                    StudyGroupJoinRequest.status == "pending",
                )
            ).all()
        }
        out: list[dict[str, object]] = []
        for g in groups:
            m_count = len(
                list(
                    session.scalars(
                        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id)
                    ).all()
                )
            )
            i_count = len(
                list(
                    session.scalars(
                        select(StudyGroupItem).where(
                            StudyGroupItem.group_id == g.id,
                            StudyGroupItem.is_approved.is_(True),
                        )
                    ).all()
                )
            )
            out.append(
                {
                    "id": g.id,
                    "name": g.name,
                    "slug": g.slug,
                    "is_public": bool(g.is_public),
                    "member_count": m_count,
                    "item_count": i_count,
                    "already_member": g.id in my_group_ids,
                    "has_pending_request": g.id in pending_ids,
                }
            )
        return out

    def join_public_group(
        self, session: Session, *, group_id: uuid.UUID, user: User
    ) -> tuple[StudyGroup, StudyGroupMember]:
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == group_id))
        if group is None or not group.is_active:
            raise ValueError("Study group not found.")
        if not group.is_public:
            raise ValueError("This group is private — use a 24h code or request to join.")
        mem = self._ensure_member(session, group_id=group.id, user_id=user.id, role="member")
        return group, mem

    def request_join(
        self, session: Session, *, group_id: uuid.UUID, user: User, message: str | None = None
    ) -> StudyGroupJoinRequest:
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == group_id))
        if group is None or not group.is_active:
            raise ValueError("Study group not found.")
        existing = session.scalar(
            select(StudyGroupMember).where(
                StudyGroupMember.group_id == group_id,
                StudyGroupMember.user_id == user.id,
            )
        )
        if existing is not None:
            raise ValueError("You are already a member of this group.")
        req = session.scalar(
            select(StudyGroupJoinRequest).where(
                StudyGroupJoinRequest.group_id == group_id,
                StudyGroupJoinRequest.user_id == user.id,
            )
        )
        if req is None:
            req = StudyGroupJoinRequest(
                group_id=group_id,
                user_id=user.id,
                status="pending",
                message=message.strip() if message else None,
            )
            session.add(req)
        else:
            req.status = "pending"
            req.message = message.strip() if message else None
            req.reviewed_by_user_id = None
        session.flush()
        return req

    def review_join_request(
        self,
        session: Session,
        *,
        group_id: uuid.UUID,
        request_id: uuid.UUID,
        reviewer: User,
        approve: bool,
    ) -> StudyGroupJoinRequest:
        req = session.scalar(
            select(StudyGroupJoinRequest).where(
                StudyGroupJoinRequest.id == request_id,
                StudyGroupJoinRequest.group_id == group_id,
            )
        )
        if req is None:
            raise ValueError("Join request not found.")
        req.status = "approved" if approve else "rejected"
        req.reviewed_by_user_id = reviewer.id
        if approve:
            self._ensure_member(session, group_id=group_id, user_id=req.user_id, role="member")
        session.flush()
        return req

    def update_group(
        self,
        session: Session,
        *,
        group_id: uuid.UUID,
        name: str | None = None,
        is_discoverable: bool | None = None,
        is_public: bool | None = None,
        require_publish_approval: bool | None = None,
    ) -> StudyGroup:
        group = session.scalar(select(StudyGroup).where(StudyGroup.id == group_id))
        if group is None or not group.is_active:
            raise ValueError("Study group not found.")
        if name is not None:
            cleaned = name.strip()
            if len(cleaned) < 2:
                raise ValueError("Group name must be at least 2 characters.")
            group.name = cleaned
        if is_discoverable is not None:
            group.is_discoverable = is_discoverable
        if is_public is not None:
            group.is_public = is_public
        if require_publish_approval is not None:
            group.require_publish_approval = require_publish_approval
        session.flush()
        return group

    def remove_member(
        self, session: Session, *, group_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        mem = session.scalar(
            select(StudyGroupMember).where(
                StudyGroupMember.group_id == group_id,
                StudyGroupMember.user_id == user_id,
            )
        )
        if mem is None:
            raise ValueError("Member not found in study group.")
        if mem.role == "owner":
            raise ValueError("Cannot remove the group leader.")
        session.delete(mem)
        session.flush()

    def add_personal_items(
        self,
        session: Session,
        *,
        group: StudyGroup,
        actor_member: StudyGroupMember,
        user_id: uuid.UUID,
        subject_ids: list[uuid.UUID],
        document_ids: list[uuid.UUID],
    ) -> list[StudyGroupItem]:
        """Link ready Personal Workspace documents into a Study Group (zero duplication)."""
        if not subject_ids and not document_ids:
            raise ValueError("Select at least one subject or file from your Personal Library.")

        personal_ws_ids = [
            ws.id
            for ws, _m in session.execute(
                select(Workspace, WorkspaceMembership)
                .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
                .where(
                    WorkspaceMembership.user_id == user_id,
                    WorkspaceMembership.status == "active",
                    Workspace.kind == "personal",
                    Workspace.is_active.is_(True),
                )
            ).all()
        ]
        if not personal_ws_ids:
            raise PermissionError("Personal workspace not found.")

        candidate_docs: list[Document] = []
        seen_doc_ids: set[uuid.UUID] = set()

        if subject_ids:
            s_docs = list(
                session.scalars(
                    select(Document)
                    .options(selectinload(Document.subject))
                    .where(
                        Document.subject_id.in_(subject_ids),
                        Document.workspace_id.in_(personal_ws_ids),
                        Document.ingestion_status == "ready",
                    )
                ).all()
            )
            for d in s_docs:
                if d.id not in seen_doc_ids:
                    candidate_docs.append(d)
                    seen_doc_ids.add(d.id)

        if document_ids:
            d_docs = list(
                session.scalars(
                    select(Document)
                    .options(selectinload(Document.subject))
                    .where(
                        Document.id.in_(document_ids),
                        Document.ingestion_status == "ready",
                    )
                ).all()
            )
            for d in d_docs:
                if d.workspace_id not in personal_ws_ids:
                    raise PermissionError(
                        "You can only add documents from your own Personal Workspace."
                    )
                if d.id not in seen_doc_ids:
                    candidate_docs.append(d)
                    seen_doc_ids.add(d.id)

        if not candidate_docs:
            raise ValueError("No ready Personal Library documents matched your selection.")

        approved = (actor_member.role == "owner") or (not group.require_publish_approval)
        added: list[StudyGroupItem] = []
        for doc in candidate_docs:
            existing = session.scalar(
                select(StudyGroupItem).where(
                    StudyGroupItem.group_id == group.id,
                    StudyGroupItem.document_id == doc.id,
                )
            )
            if existing is not None:
                added.append(existing)
                continue
            item = StudyGroupItem(
                group_id=group.id,
                subject_id=doc.subject_id,
                document_id=doc.id,
                shared_by_user_id=user_id,
                is_approved=approved,
            )
            session.add(item)
            added.append(item)
        session.flush()
        return added

    def approve_item(
        self, session: Session, *, group_id: uuid.UUID, item_id: uuid.UUID
    ) -> StudyGroupItem:
        item = session.scalar(
            select(StudyGroupItem).where(
                StudyGroupItem.id == item_id,
                StudyGroupItem.group_id == group_id,
            )
        )
        if item is None:
            raise ValueError("Shared item not found.")
        item.is_approved = True
        session.flush()
        return item

    def remove_item(
        self,
        session: Session,
        *,
        group_id: uuid.UUID,
        item_id: uuid.UUID,
        actor_member: StudyGroupMember,
    ) -> None:
        item = session.scalar(
            select(StudyGroupItem).where(
                StudyGroupItem.id == item_id,
                StudyGroupItem.group_id == group_id,
            )
        )
        if item is None:
            raise ValueError("Shared item not found.")
        if actor_member.role != "owner" and item.shared_by_user_id != actor_member.user_id:
            raise PermissionError("You can only remove items you shared to this group.")
        session.delete(item)
        session.flush()

    def user_can_read_document(
        self, session: Session, *, user_id: uuid.UUID, document_id: uuid.UUID
    ) -> bool:
        """Return True if document is shared & approved in any Study Group the user belongs to."""
        row = session.scalar(
            select(StudyGroupItem)
            .join(StudyGroupMember, StudyGroupMember.group_id == StudyGroupItem.group_id)
            .join(StudyGroup, StudyGroup.id == StudyGroupItem.group_id)
            .where(
                StudyGroupItem.document_id == document_id,
                StudyGroupItem.is_approved.is_(True),
                StudyGroupMember.user_id == user_id,
                StudyGroup.is_active.is_(True),
            )
        )
        return row is not None
