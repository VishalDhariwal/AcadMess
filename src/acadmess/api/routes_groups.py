"""REST endpoints for Personal-Account native Study Groups (/api/groups)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from acadmess.api.deps import PortalApiDep
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.schemas import (
    GroupJoinRequestCreate,
    GroupSearchOut,
    RedeemInviteRequest,
    StudyGroupCreate,
    StudyGroupUpdate,
)
from acadmess.db.models import (
    StudyGroup,
    StudyGroupItem,
    StudyGroupJoinRequest,
    StudyGroupMember,
    User,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])


class GroupOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    role: str
    is_discoverable: bool
    is_public: bool
    require_publish_approval: bool


class GroupInviteInfoOut(BaseModel):
    group_id: uuid.UUID
    code: str
    expires_at: datetime
    seconds_remaining: int
    join_url: str
    is_owner: bool = False


class GroupAddPersonalRequest(BaseModel):
    subject_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class GroupItemOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    subject_id: uuid.UUID
    document_id: uuid.UUID
    shared_by_user_id: uuid.UUID
    is_approved: bool


def _require_group_member(
    ctx: PortalApiDep, group_id: uuid.UUID, *, require_owner: bool = False
) -> tuple[StudyGroup, StudyGroupMember, User]:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        group, mem = ctx.container.group_service.get_group_and_member(
            session, group_id=group_id, user_id=user.id
        )
        if group is None or mem is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a member of this study group.",
            )
        if require_owner and mem.role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the group leader can perform this action.",
            )
        return group, mem, user


def _invite_out(ctx: PortalApiDep, inv, *, is_owner: bool) -> GroupInviteInfoOut:
    now = datetime.now(UTC)
    exp = inv.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    remaining = max(0, int((exp - now).total_seconds()))
    base = ctx.container.settings.public_base_url.rstrip("/")
    return GroupInviteInfoOut(
        group_id=inv.group_id,
        code=inv.code,
        expires_at=exp,
        seconds_remaining=remaining,
        join_url=f"{base}/join?code={inv.code}",
        is_owner=is_owner,
    )


@router.get("", response_model=list[GroupOut])
def list_my_groups(ctx: PortalApiDep) -> list[GroupOut]:
    if ctx.user is None:
        return []
    with ctx.container.session_provider() as session:
        pairs = ctx.container.group_service.list_user_groups(session, ctx.user.id)
        return [
            GroupOut(
                id=g.id,
                slug=g.slug,
                name=g.name,
                role=m.role,
                is_discoverable=g.is_discoverable,
                is_public=g.is_public,
                require_publish_approval=g.require_publish_approval,
            )
            for g, m in pairs
        ]


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(payload: StudyGroupCreate, ctx: PortalApiDep) -> GroupOut:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            g, _inv = ctx.container.group_service.create_group(
                session,
                name=payload.name,
                owner=user,
                is_discoverable=payload.is_discoverable,
                is_public=payload.is_public,
                require_publish_approval=payload.require_publish_approval,
                settings=ctx.container.settings,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return GroupOut(
            id=g.id,
            slug=g.slug,
            name=g.name,
            role="owner",
            is_discoverable=g.is_discoverable,
            is_public=g.is_public,
            require_publish_approval=g.require_publish_approval,
        )


@router.get("/search", response_model=list[GroupSearchOut])
def search_groups(request: Request, ctx: PortalApiDep, q: str = "") -> list[GroupSearchOut]:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    enforce_account_limit(request, "discovery", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        rows = ctx.container.group_service.search_groups(session, query=q, user_id=ctx.user.id)
        return [
            GroupSearchOut(
                id=r["id"],  # type: ignore[arg-type]
                name=str(r["name"]),
                slug=str(r["slug"]),
                is_public=bool(r["is_public"]),
                member_count=int(r["member_count"]),  # type: ignore[arg-type]
                subject_count=int(r["item_count"]),  # type: ignore[arg-type]
                already_member=bool(r["already_member"]),
                has_pending_request=bool(r["has_pending_request"]),
            )
            for r in rows
        ]


@router.post("/join-code", response_model=GroupOut)
def join_group_by_code(
    payload: RedeemInviteRequest, ctx: PortalApiDep, request: Request
) -> GroupOut:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            g, m = ctx.container.group_service.join_by_code(session, code=payload.code, user=user)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invite code is invalid or unavailable.",
            ) from exc
        return GroupOut(
            id=g.id,
            slug=g.slug,
            name=g.name,
            role=m.role,
            is_discoverable=g.is_discoverable,
            is_public=g.is_public,
            require_publish_approval=g.require_publish_approval,
        )


@router.post("/{group_id}/join-public", response_model=GroupOut)
def join_public_group(group_id: uuid.UUID, ctx: PortalApiDep, request: Request) -> GroupOut:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            g, m = ctx.container.group_service.join_public_group(
                session, group_id=group_id, user=user
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return GroupOut(
            id=g.id,
            slug=g.slug,
            name=g.name,
            role=m.role,
            is_discoverable=g.is_discoverable,
            is_public=g.is_public,
            require_publish_approval=g.require_publish_approval,
        )


@router.post("/{group_id}/join-requests", status_code=status.HTTP_201_CREATED)
def request_join_group(
    group_id: uuid.UUID, payload: GroupJoinRequestCreate, ctx: PortalApiDep, request: Request
) -> dict[str, str]:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            req = ctx.container.group_service.request_join(
                session, group_id=group_id, user=user, message=payload.message
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return {"id": str(req.id), "status": req.status}


@router.post("/{group_id}/join-requests/{request_id}/review")
def review_join_request(
    group_id: uuid.UUID,
    request_id: uuid.UUID,
    ctx: PortalApiDep,
    approve: bool = True,
) -> dict[str, str]:
    _g, _m, reviewer = _require_group_member(ctx, group_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            req = ctx.container.group_service.review_join_request(
                session,
                group_id=group_id,
                request_id=request_id,
                reviewer=reviewer,
                approve=approve,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return {"id": str(req.id), "status": req.status}


@router.get("/{group_id}/invite", response_model=GroupInviteInfoOut)
def get_group_invite(group_id: uuid.UUID, ctx: PortalApiDep) -> GroupInviteInfoOut:
    _g, mem, user = _require_group_member(ctx, group_id, require_owner=False)
    with ctx.container.session_provider() as session:
        inv = ctx.container.group_service.get_or_rotate_invite(
            session,
            group_id=group_id,
            actor_user_id=user.id,
            force_refresh=False,
            settings=ctx.container.settings,
        )
        return _invite_out(ctx, inv, is_owner=(mem.role == "owner"))


@router.post("/{group_id}/invite/refresh", response_model=GroupInviteInfoOut)
def refresh_group_invite(group_id: uuid.UUID, ctx: PortalApiDep) -> GroupInviteInfoOut:
    _g, _m, user = _require_group_member(ctx, group_id, require_owner=True)
    with ctx.container.session_provider() as session:
        inv = ctx.container.group_service.get_or_rotate_invite(
            session,
            group_id=group_id,
            actor_user_id=user.id,
            force_refresh=True,
            settings=ctx.container.settings,
        )
        return _invite_out(ctx, inv, is_owner=True)


@router.patch("/{group_id}", response_model=GroupOut)
def update_group(group_id: uuid.UUID, payload: StudyGroupUpdate, ctx: PortalApiDep) -> GroupOut:
    _g, mem, _u = _require_group_member(ctx, group_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            g = ctx.container.group_service.update_group(
                session,
                group_id=group_id,
                name=payload.name,
                is_discoverable=payload.is_discoverable,
                is_public=payload.is_public,
                require_publish_approval=payload.require_publish_approval,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return GroupOut(
            id=g.id,
            slug=g.slug,
            name=g.name,
            role=mem.role,
            is_discoverable=g.is_discoverable,
            is_public=g.is_public,
            require_publish_approval=g.require_publish_approval,
        )


@router.delete("/{group_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_group_member(group_id: uuid.UUID, user_id: uuid.UUID, ctx: PortalApiDep) -> Response:
    _require_group_member(ctx, group_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            ctx.container.group_service.remove_member(session, group_id=group_id, user_id=user_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{group_id}/items",
    response_model=list[GroupItemOut],
    status_code=status.HTTP_201_CREATED,
)
def add_personal_items_to_group(
    group_id: uuid.UUID,
    payload: GroupAddPersonalRequest,
    ctx: PortalApiDep,
) -> list[GroupItemOut]:
    _g, _m, _u = _require_group_member(ctx, group_id, require_owner=False)
    with ctx.container.session_provider() as session:
        group, mem = ctx.container.group_service.get_group_and_member(
            session,
            group_id=group_id,
            user_id=ctx.user.id,  # type: ignore[union-attr]
        )
        assert group is not None and mem is not None
        try:
            items = ctx.container.group_service.add_personal_items(
                session,
                group=group,
                actor_member=mem,
                user_id=mem.user_id,
                subject_ids=payload.subject_ids,
                document_ids=payload.document_ids,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return [
            GroupItemOut(
                id=it.id,
                group_id=it.group_id,
                subject_id=it.subject_id,
                document_id=it.document_id,
                shared_by_user_id=it.shared_by_user_id,
                is_approved=it.is_approved,
            )
            for it in items
        ]


@router.post("/{group_id}/items/{item_id}/approve", response_model=GroupItemOut)
def approve_group_item(group_id: uuid.UUID, item_id: uuid.UUID, ctx: PortalApiDep) -> GroupItemOut:
    _require_group_member(ctx, group_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            it = ctx.container.group_service.approve_item(
                session, group_id=group_id, item_id=item_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return GroupItemOut(
            id=it.id,
            group_id=it.group_id,
            subject_id=it.subject_id,
            document_id=it.document_id,
            shared_by_user_id=it.shared_by_user_id,
            is_approved=it.is_approved,
        )


@router.delete("/{group_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_group_item(group_id: uuid.UUID, item_id: uuid.UUID, ctx: PortalApiDep) -> Response:
    _g, mem, _u = _require_group_member(ctx, group_id, require_owner=False)
    with ctx.container.session_provider() as session:
        try:
            ctx.container.group_service.remove_item(
                session, group_id=group_id, item_id=item_id, actor_member=mem
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Keep unused model imports referenced cleanly if needed for future queries
_ = (StudyGroupItem, StudyGroupJoinRequest, select)
