"""REST endpoints for workspace switching, members, teacher assignments, and invite codes."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import WORKSPACE_COOKIE_NAME, PortalApiDep, PortalContext
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.schemas import (
    DocumentOut,
    GroupInviteOut,
    GroupJoinRequestCreate,
    GroupJoinRequestOut,
    GroupSearchOut,
    InviteCodeCreate,
    InviteCodeOut,
    PersonalSubjectTreeOut,
    QuotaUsageOut,
    RedeemInviteRequest,
    SharePersonalDocsRequest,
    StudyGroupCreate,
    StudyGroupUpdate,
    SubjectInstructorAssign,
    WorkspaceMemberCreate,
    WorkspaceMemberOut,
    WorkspaceOut,
    WorkspaceSwitchRequest,
)
from acadmess.db.models import (
    Document,
    Subject,
    SubjectInstructor,
    User,
    WorkspaceInviteCode,
    WorkspaceJoinRequest,
    WorkspaceMembership,
)
from acadmess.services.sharing import share_personal_document_to_group

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _require_university_workspace_admin(ctx: PortalContext, workspace_id: uuid.UUID) -> None:
    """Ensure the authenticated user is an active University Workspace admin for workspace_id."""
    if ctx.user is None and ctx.role == "admin":
        # Static bearer token / dev mode admin override
        return
    match = next(
        ((ws, mem) for ws, mem in ctx.memberships if ws.id == workspace_id),
        None,
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this workspace.",
        )
    ws, mem = match
    if ws.kind != "university" or mem.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="University workspace admin privileges required.",
        )


@router.get("", response_model=list[WorkspaceOut])
def list_my_workspaces(ctx: PortalApiDep) -> list[WorkspaceOut]:
    """List workspaces the current user belongs to along with quota usage."""
    with ctx.container.session_provider() as session:
        out: list[WorkspaceOut] = []
        for ws, mem in ctx.memberships:
            q = ctx.container.workspace_service.get_quota_usage(session, ws.id)
            out.append(
                WorkspaceOut(
                    id=ws.id,
                    slug=ws.slug,
                    name=ws.name,
                    kind=ws.kind,
                    role=mem.role,
                    program=mem.program,
                    current_semester=mem.current_semester,
                    quota=QuotaUsageOut(
                        used_bytes=q.used_bytes,
                        used_documents=q.used_documents,
                        used_pages=q.used_pages,
                        max_storage_bytes=q.max_storage_bytes,
                        max_documents=q.max_documents,
                        max_pages=q.max_pages,
                        used_mb=q.used_mb,
                        max_mb=q.max_mb,
                        percent_used=q.percent_used,
                    ),
                )
            )
        return out


@router.post("/switch", response_model=WorkspaceOut)
def switch_workspace(
    payload: WorkspaceSwitchRequest,
    ctx: PortalApiDep,
    response: Response,
) -> WorkspaceOut:
    """Persist the user's active workspace selection into the portal cookie."""
    match = next(
        ((ws, mem) for ws, mem in ctx.memberships if ws.id == payload.workspace_id),
        None,
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of the requested workspace.",
        )
    ws, mem = match
    response.set_cookie(
        key=WORKSPACE_COOKIE_NAME,
        value=str(ws.id),
        httponly=True,
        samesite="lax",
        secure=(ctx.container.settings.env_mode == "production"),
        max_age=43200,
    )
    with ctx.container.session_provider() as session:
        q = ctx.container.workspace_service.get_quota_usage(session, ws.id)
        return WorkspaceOut(
            id=ws.id,
            slug=ws.slug,
            name=ws.name,
            kind=ws.kind,
            role=mem.role,
            program=mem.program,
            current_semester=mem.current_semester,
            quota=QuotaUsageOut(
                used_bytes=q.used_bytes,
                used_documents=q.used_documents,
                used_pages=q.used_pages,
                max_storage_bytes=q.max_storage_bytes,
                max_documents=q.max_documents,
                max_pages=q.max_pages,
                used_mb=q.used_mb,
                max_mb=q.max_mb,
                percent_used=q.percent_used,
            ),
        )


@router.post("/join-invite", response_model=WorkspaceOut)
def join_via_invite_code(
    payload: RedeemInviteRequest,
    ctx: PortalApiDep,
    response: Response,
    request: Request,
) -> WorkspaceOut:
    """Allow an authenticated user to join a university workspace using a student invite code."""
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User session required to redeem an invite code.",
        )
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            mem = ctx.container.workspace_service.redeem_student_invite_code(
                session, code=payload.code, user=user
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invite code is invalid or unavailable.",
            ) from exc
        ws = ctx.container.workspace_service.get_workspace(session, workspace_id=mem.workspace_id)
        if ws is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found."
            )
        q = ctx.container.workspace_service.get_quota_usage(session, ws.id)

    response.set_cookie(
        key=WORKSPACE_COOKIE_NAME,
        value=str(ws.id),
        httponly=True,
        samesite="lax",
        secure=(ctx.container.settings.env_mode == "production"),
        max_age=43200,
    )
    return WorkspaceOut(
        id=ws.id,
        slug=ws.slug,
        name=ws.name,
        kind=ws.kind,
        role=mem.role,
        program=mem.program,
        current_semester=mem.current_semester,
        quota=QuotaUsageOut(
            used_bytes=q.used_bytes,
            used_documents=q.used_documents,
            used_pages=q.used_pages,
            max_storage_bytes=q.max_storage_bytes,
            max_documents=q.max_documents,
            max_pages=q.max_pages,
            used_mb=q.used_mb,
            max_mb=q.max_mb,
            percent_used=q.percent_used,
        ),
    )


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberOut])
def list_workspace_members(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
) -> list[WorkspaceMemberOut]:
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        rows = session.execute(
            select(WorkspaceMembership, User)
            .join(User, WorkspaceMembership.user_id == User.id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.role, User.email)
        ).all()
        return [
            WorkspaceMemberOut(
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=mem.role,
                program=mem.program,
                current_semester=mem.current_semester,
                status=mem.status,
            )
            for mem, user in rows
        ]


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def add_or_update_workspace_member(
    workspace_id: uuid.UUID,
    payload: WorkspaceMemberCreate,
    ctx: PortalApiDep,
) -> WorkspaceMemberOut:
    """Create or attach an approved teacher, student, or admin to a University Workspace."""
    _require_university_workspace_admin(ctx, workspace_id)
    role = payload.role.strip().lower()
    if role not in {"admin", "teacher", "student"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="University workspace role must be 'admin', 'teacher', or 'student'.",
        )
    with ctx.container.session_provider() as session:
        ws = ctx.container.workspace_service.get_workspace(session, workspace_id=workspace_id)
        if ws is None or ws.kind != "university":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="University workspace not found."
            )
        user = ctx.container.user_service.get_by_email(session, payload.email)
        if user is None:
            if not payload.password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password (min 8 chars) is required when creating a new user account.",
                )
            user = ctx.container.user_service.create_user(
                session,
                email=payload.email,
                password=payload.password,
                full_name=payload.full_name.strip() or payload.email.split("@")[0],
                role=role,
                university=ws.name,
                program=payload.program,
                current_semester=payload.current_semester,
            )
        mem = ctx.container.workspace_service.assign_member(
            session,
            workspace_id=ws.id,
            user_id=user.id,
            role=role,
            program=payload.program,
            current_semester=payload.current_semester,
            status="active",
        )
        if role == "student" and payload.program and payload.current_semester:
            ctx.container.user_service.sync_testing_enrollments(
                session,
                user=user,
                university=ws.name,
                program=payload.program,
                semester=payload.current_semester,
            )
        return WorkspaceMemberOut(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=mem.role,
            program=mem.program,
            current_semester=mem.current_semester,
            status=mem.status,
        )


@router.post("/{workspace_id}/instructors", status_code=status.HTTP_201_CREATED)
def assign_subject_instructor(
    workspace_id: uuid.UUID,
    payload: SubjectInstructorAssign,
    ctx: PortalApiDep,
) -> dict[str, str]:
    """Assign an approved workspace teacher to manage a specific subject."""
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        subj = ctx.container.course_service.get_subject_by_code(
            session, payload.subject_code, workspace_id=workspace_id
        )
        if subj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Subject {payload.subject_code!r} not found in workspace.",
            )
        user = ctx.container.user_service.get_by_email(session, payload.email)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {payload.email!r} not found.",
            )
        try:
            row = ctx.container.workspace_service.assign_subject_instructor(
                session, subject_id=subj.id, user_id=user.id
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return {
            "id": str(row.id),
            "subject_code": subj.code,
            "email": user.email,
        }


@router.delete(
    "/{workspace_id}/instructors/{subject_id}/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_subject_instructor(
    workspace_id: uuid.UUID,
    subject_id: uuid.UUID,
    user_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        row = session.scalar(
            select(SubjectInstructor)
            .options(selectinload(SubjectInstructor.subject))
            .where(
                SubjectInstructor.subject_id == subject_id,
                SubjectInstructor.user_id == user_id,
            )
        )
        if row is None or row.subject.workspace_id != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Instructor assignment not found."
            )
        session.delete(row)
        session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workspace_id}/invites", response_model=list[InviteCodeOut])
def list_invite_codes(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
) -> list[InviteCodeOut]:
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        rows = session.scalars(
            select(WorkspaceInviteCode)
            .where(WorkspaceInviteCode.workspace_id == workspace_id)
            .order_by(WorkspaceInviteCode.created_at.desc())
        ).all()
        return [
            InviteCodeOut(
                id=r.id,
                workspace_id=r.workspace_id,
                code=r.code,
                role=r.role,
                program=r.program,
                semester=r.semester,
                max_uses=r.max_uses,
                used_count=r.used_count,
                expires_at=r.expires_at,
                is_active=r.is_active,
            )
            for r in rows
        ]


@router.post(
    "/{workspace_id}/invites",
    response_model=InviteCodeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_invite_code(
    workspace_id: uuid.UUID,
    payload: InviteCodeCreate,
    ctx: PortalApiDep,
) -> InviteCodeOut:
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        try:
            inv = ctx.container.workspace_service.create_student_invite_code(
                session,
                workspace_id=workspace_id,
                program=payload.program,
                semester=payload.semester,
                created_by_user_id=ctx.user.id if ctx.user else None,
                code=payload.code,
                max_uses=payload.max_uses,
                expires_in_days=payload.expires_in_days,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return InviteCodeOut(
            id=inv.id,
            workspace_id=inv.workspace_id,
            code=inv.code,
            role=inv.role,
            program=inv.program or "",
            semester=inv.semester or 0,
            max_uses=inv.max_uses,
            used_count=inv.used_count,
            expires_at=inv.expires_at,
            is_active=inv.is_active,
        )


@router.delete("/{workspace_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_invite_code(
    workspace_id: uuid.UUID,
    invite_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    _require_university_workspace_admin(ctx, workspace_id)
    with ctx.container.session_provider() as session:
        inv = session.scalar(
            select(WorkspaceInviteCode).where(
                WorkspaceInviteCode.id == invite_id,
                WorkspaceInviteCode.workspace_id == workspace_id,
            )
        )
        if inv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Invite code not found."
            )
        inv.is_active = False
        session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _require_group_membership(
    ctx: PortalContext, workspace_id: uuid.UUID, *, require_owner: bool = False
) -> tuple[object, object]:
    match = next(
        ((ws, mem) for ws, mem in ctx.memberships if ws.id == workspace_id),
        None,
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this study group.",
        )
    ws, mem = match
    if ws.kind != "group":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is not a study group.",
        )
    if require_owner and mem.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group leader can perform this action.",
        )
    return ws, mem


def _build_group_invite_out(
    ctx: PortalContext,
    inv: WorkspaceInviteCode,
    *,
    is_owner: bool,
) -> GroupInviteOut:
    now = datetime.now(UTC)
    exp = inv.expires_at or now
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    remaining = max(0, int((exp - now).total_seconds()))
    base = ctx.container.settings.public_base_url.rstrip("/")
    return GroupInviteOut(
        workspace_id=inv.workspace_id,
        code=inv.code,
        expires_at=exp,
        seconds_remaining=remaining,
        join_url=f"{base}/join?code={inv.code}",
        is_owner=is_owner,
    )


@router.post("/groups", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_study_group(
    payload: StudyGroupCreate,
    ctx: PortalApiDep,
    response: Response,
) -> WorkspaceOut:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user session required to create a study group.",
        )
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            ws, _inv = ctx.container.workspace_service.create_study_group(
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
        q = ctx.container.workspace_service.get_quota_usage(session, ws.id)

    response.set_cookie(
        key=WORKSPACE_COOKIE_NAME,
        value=str(ws.id),
        httponly=True,
        samesite="lax",
        secure=(ctx.container.settings.env_mode == "production"),
        max_age=43200,
    )
    return WorkspaceOut(
        id=ws.id,
        slug=ws.slug,
        name=ws.name,
        kind=ws.kind,
        role="owner",
        quota=QuotaUsageOut(
            used_bytes=q.used_bytes,
            used_documents=q.used_documents,
            used_pages=q.used_pages,
            max_storage_bytes=q.max_storage_bytes,
            max_documents=q.max_documents,
            max_pages=q.max_pages,
            used_mb=q.used_mb,
            max_mb=q.max_mb,
            percent_used=q.percent_used,
        ),
    )


@router.get("/{workspace_id}/group-invite", response_model=GroupInviteOut)
def get_group_invite_code(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
) -> GroupInviteOut:
    """Any group member can view/share the active 24h code (auto-rotates if expired)."""
    _ws, mem = _require_group_membership(ctx, workspace_id, require_owner=False)
    with ctx.container.session_provider() as session:
        inv = ctx.container.workspace_service.get_or_rotate_group_invite_code(
            session,
            workspace_id=workspace_id,
            actor_user_id=ctx.user.id if ctx.user else None,
            force_refresh=False,
            settings=ctx.container.settings,
        )
        return _build_group_invite_out(ctx, inv, is_owner=(mem.role == "owner"))


@router.post("/{workspace_id}/group-invite/refresh", response_model=GroupInviteOut)
def refresh_group_invite_code(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
) -> GroupInviteOut:
    """Group leader immediately rotates the 24h invite code and invalidates the old one."""
    _require_group_membership(ctx, workspace_id, require_owner=True)
    with ctx.container.session_provider() as session:
        inv = ctx.container.workspace_service.get_or_rotate_group_invite_code(
            session,
            workspace_id=workspace_id,
            actor_user_id=ctx.user.id if ctx.user else None,
            force_refresh=True,
            settings=ctx.container.settings,
        )
        return _build_group_invite_out(ctx, inv, is_owner=True)


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_group_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    _require_group_membership(ctx, workspace_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            ctx.container.workspace_service.remove_group_member(
                session, workspace_id=workspace_id, user_id=user_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/groups/search", response_model=list[GroupSearchOut])
def search_study_groups(
    request: Request,
    ctx: PortalApiDep,
    q: str = "",
) -> list[GroupSearchOut]:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to search study groups.",
        )
    enforce_account_limit(request, "discovery", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        rows = ctx.container.workspace_service.search_groups(session, query=q, user_id=ctx.user.id)
        return [GroupSearchOut(**r) for r in rows]


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_study_group(
    workspace_id: uuid.UUID,
    payload: StudyGroupUpdate,
    ctx: PortalApiDep,
) -> WorkspaceOut:
    _ws, mem = _require_group_membership(ctx, workspace_id, require_owner=True)
    with ctx.container.session_provider() as session:
        try:
            ws = ctx.container.workspace_service.update_group_settings(
                session,
                workspace_id=workspace_id,
                name=payload.name,
                is_discoverable=payload.is_discoverable,
                is_public=payload.is_public,
                require_publish_approval=payload.require_publish_approval,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        q = ctx.container.workspace_service.get_quota_usage(session, ws.id)
        return WorkspaceOut(
            id=ws.id,
            slug=ws.slug,
            name=ws.name,
            kind=ws.kind,
            role=mem.role,
            quota=QuotaUsageOut(
                used_bytes=q.used_bytes,
                used_documents=q.used_documents,
                used_pages=q.used_pages,
                max_storage_bytes=q.max_storage_bytes,
                max_documents=q.max_documents,
                max_pages=q.max_pages,
                used_mb=q.used_mb,
                max_mb=q.max_mb,
                percent_used=q.percent_used,
            ),
        )


@router.post("/{workspace_id}/join-public", response_model=WorkspaceOut)
def join_public_study_group(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
    response: Response,
    request: Request,
) -> WorkspaceOut:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to join a study group.",
        )
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            mem = ctx.container.workspace_service.join_public_group(
                session, workspace_id=workspace_id, user=user
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        ws = ctx.container.workspace_service.get_workspace(session, workspace_id=workspace_id)
        assert ws is not None
        q = ctx.container.workspace_service.get_quota_usage(session, ws.id)

    response.set_cookie(
        key=WORKSPACE_COOKIE_NAME,
        value=str(ws.id),
        httponly=True,
        samesite="lax",
        secure=(ctx.container.settings.env_mode == "production"),
        max_age=43200,
    )
    return WorkspaceOut(
        id=ws.id,
        slug=ws.slug,
        name=ws.name,
        kind=ws.kind,
        role=mem.role,
        quota=QuotaUsageOut(
            used_bytes=q.used_bytes,
            used_documents=q.used_documents,
            used_pages=q.used_pages,
            max_storage_bytes=q.max_storage_bytes,
            max_documents=q.max_documents,
            max_pages=q.max_pages,
            used_mb=q.used_mb,
            max_mb=q.max_mb,
            percent_used=q.percent_used,
        ),
    )


@router.get("/{workspace_id}/join-requests", response_model=list[GroupJoinRequestOut])
def list_group_join_requests(
    workspace_id: uuid.UUID,
    ctx: PortalApiDep,
) -> list[GroupJoinRequestOut]:
    _require_group_membership(ctx, workspace_id, require_owner=True)
    with ctx.container.session_provider() as session:
        rows = session.execute(
            select(WorkspaceJoinRequest, User)
            .join(User, WorkspaceJoinRequest.user_id == User.id)
            .where(
                WorkspaceJoinRequest.workspace_id == workspace_id,
                WorkspaceJoinRequest.status == "pending",
            )
            .order_by(WorkspaceJoinRequest.created_at.desc())
        ).all()
        return [
            GroupJoinRequestOut(
                id=req.id,
                workspace_id=req.workspace_id,
                user_id=req.user_id,
                email=u.email,
                full_name=u.full_name,
                status=req.status,
                message=req.message,
                created_at=req.created_at,
            )
            for req, u in rows
        ]


@router.post(
    "/{workspace_id}/join-requests",
    response_model=GroupJoinRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def request_to_join_group(
    workspace_id: uuid.UUID,
    payload: GroupJoinRequestCreate,
    ctx: PortalApiDep,
    request: Request,
) -> GroupJoinRequestOut:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to request group access.",
        )
    enforce_account_limit(request, "invite", str(ctx.user.id))
    with ctx.container.session_provider() as session:
        user = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            req = ctx.container.workspace_service.request_join_group(
                session, workspace_id=workspace_id, user=user, message=payload.message
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return GroupJoinRequestOut(
            id=req.id,
            workspace_id=req.workspace_id,
            user_id=req.user_id,
            email=user.email,
            full_name=user.full_name,
            status=req.status,
            message=req.message,
            created_at=req.created_at,
        )


@router.post(
    "/{workspace_id}/join-requests/{request_id}/review",
    response_model=GroupJoinRequestOut,
)
def review_group_join_request(
    workspace_id: uuid.UUID,
    request_id: uuid.UUID,
    ctx: PortalApiDep,
    approve: bool = True,
) -> GroupJoinRequestOut:
    _require_group_membership(ctx, workspace_id, require_owner=True)
    assert ctx.user is not None
    with ctx.container.session_provider() as session:
        reviewer = ctx.container.user_service.get_by_id(session, ctx.user.id)
        assert reviewer is not None
        try:
            req = ctx.container.workspace_service.review_join_request(
                session,
                workspace_id=workspace_id,
                request_id=request_id,
                reviewer=reviewer,
                approve=approve,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        u = ctx.container.user_service.get_by_id(session, req.user_id)
        return GroupJoinRequestOut(
            id=req.id,
            workspace_id=req.workspace_id,
            user_id=req.user_id,
            email=u.email if u else "",
            full_name=u.full_name if u else "",
            status=req.status,
            message=req.message,
            created_at=req.created_at,
        )


@router.get("/personal/subjects", response_model=list[PersonalSubjectTreeOut])
def list_personal_shareable_subjects(ctx: PortalApiDep) -> list[PersonalSubjectTreeOut]:
    """List Personal Workspace subjects and their ready documents for Study Group sharing."""
    if ctx.user is None:
        return []
    personal_ws_ids = [ws.id for ws, _mem in ctx.memberships if ws.kind == "personal"]
    if not personal_ws_ids:
        return []
    with ctx.container.session_provider() as session:
        subjects = list(
            session.scalars(
                select(Subject)
                .where(Subject.workspace_id.in_(personal_ws_ids))
                .order_by(Subject.code)
            ).all()
        )
        docs = list(
            session.scalars(
                select(Document)
                .where(
                    Document.workspace_id.in_(personal_ws_ids),
                    Document.ingestion_status == "ready",
                )
                .order_by(Document.doc_order, Document.created_at)
            ).all()
        )
        docs_by_subj: dict[uuid.UUID, list[DocumentOut]] = {}
        for d in docs:
            docs_by_subj.setdefault(d.subject_id, []).append(
                DocumentOut(
                    id=d.id,
                    subject_id=d.subject_id,
                    unit_id=d.unit_id,
                    doc_order=d.doc_order,
                    title=d.title,
                    doc_type=d.doc_type,
                    source_filename=d.source_filename,
                    total_pages=d.total_pages,
                    ingestion_status=d.ingestion_status,
                    is_published=d.is_published,
                    version_group_id=d.version_group_id or d.id,
                    version_number=d.version_number,
                    previous_version_id=d.previous_version_id,
                    file_size_bytes=d.file_size_bytes,
                    uploaded_by_user_id=d.uploaded_by_user_id,
                    metadata_json=d.metadata_json,
                    created_at=d.created_at,
                )
            )
        return [
            PersonalSubjectTreeOut(
                id=s.id,
                code=s.code,
                name=s.name,
                documents=docs_by_subj.get(s.id, []),
            )
            for s in subjects
        ]


@router.get("/personal/documents", response_model=list[DocumentOut])
def list_personal_shareable_documents(ctx: PortalApiDep) -> list[DocumentOut]:
    """List ready documents in the user's Personal Workspace for sharing to a Study Group."""
    if ctx.user is None:
        return []
    personal_ws_ids = [ws.id for ws, mem in ctx.memberships if ws.kind == "personal"]
    if not personal_ws_ids:
        return []
    with ctx.container.session_provider() as session:
        docs = list(
            session.scalars(
                select(Document)
                .options(selectinload(Document.subject))
                .where(
                    Document.workspace_id.in_(personal_ws_ids),
                    Document.ingestion_status == "ready",
                )
                .order_by(Document.created_at.desc())
            ).all()
        )
        return [
            DocumentOut(
                id=d.id,
                subject_id=d.subject_id,
                unit_id=d.unit_id,
                doc_order=d.doc_order,
                title=f"[{d.subject.code}] {d.title}" if d.subject else d.title,
                doc_type=d.doc_type,
                source_filename=d.source_filename,
                total_pages=d.total_pages,
                ingestion_status=d.ingestion_status,
                is_published=d.is_published,
                version_group_id=d.version_group_id or d.id,
                version_number=d.version_number,
                previous_version_id=d.previous_version_id,
                file_size_bytes=d.file_size_bytes,
                uploaded_by_user_id=d.uploaded_by_user_id,
                metadata_json=d.metadata_json,
                created_at=d.created_at,
            )
            for d in docs
        ]


@router.post(
    "/{workspace_id}/share-documents",
    response_model=list[DocumentOut],
    status_code=status.HTTP_201_CREATED,
)
def share_personal_documents_into_group(
    workspace_id: uuid.UUID,
    payload: SharePersonalDocsRequest,
    ctx: PortalApiDep,
) -> list[DocumentOut]:
    _ws, mem = _require_group_membership(ctx, workspace_id, require_owner=False)
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    if not payload.document_ids and not payload.subject_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least one subject or document to share.",
        )
    personal_ws_ids = [ws.id for ws, _mem in ctx.memberships if ws.kind == "personal"]
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        actor = ctx.container.user_service.get_by_id(session, ctx.user.id)
        if actor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        doc_ids: list[uuid.UUID] = list(payload.document_ids)
        seen_ids = set(doc_ids)
        if payload.subject_ids:
            subj_docs = list(
                session.scalars(
                    select(Document).where(
                        Document.subject_id.in_(payload.subject_ids),
                        Document.workspace_id.in_(personal_ws_ids),
                        Document.ingestion_status == "ready",
                    )
                ).all()
            )
            for sd in subj_docs:
                if sd.id not in seen_ids:
                    doc_ids.append(sd.id)
                    seen_ids.add(sd.id)

        cloned: list[DocumentOut] = []
        for doc_id in doc_ids:
            try:
                doc = share_personal_document_to_group(
                    session,
                    storage,
                    ctx.container.workspace_service,
                    source_document_id=doc_id,
                    target_group_id=workspace_id,
                    actor_user=actor,
                    actor_role=mem.role,
                    target_subject_code=payload.target_subject_code,
                    target_subject_name=payload.target_subject_name,
                    publish=payload.publish,
                )
            except PermissionError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                ) from exc
            cloned.append(
                DocumentOut(
                    id=doc.id,
                    subject_id=doc.subject_id,
                    unit_id=doc.unit_id,
                    doc_order=doc.doc_order,
                    title=doc.title,
                    doc_type=doc.doc_type,
                    source_filename=doc.source_filename,
                    total_pages=doc.total_pages,
                    ingestion_status=doc.ingestion_status,
                    is_published=doc.is_published,
                    version_group_id=doc.version_group_id or doc.id,
                    version_number=doc.version_number,
                    previous_version_id=doc.previous_version_id,
                    file_size_bytes=doc.file_size_bytes,
                    uploaded_by_user_id=doc.uploaded_by_user_id,
                    metadata_json=doc.metadata_json,
                    created_at=doc.created_at,
                )
            )
        return cloned
