"""REST endpoints for workspace switching, members, teacher assignments, and invite codes."""

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import WORKSPACE_COOKIE_NAME, PortalApiDep, PortalContext
from acadmess.api.schemas import (
    InviteCodeCreate,
    InviteCodeOut,
    QuotaUsageOut,
    RedeemInviteRequest,
    SubjectInstructorAssign,
    WorkspaceMemberCreate,
    WorkspaceMemberOut,
    WorkspaceOut,
    WorkspaceSwitchRequest,
)
from acadmess.db.models import SubjectInstructor, User, WorkspaceInviteCode, WorkspaceMembership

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
) -> WorkspaceOut:
    """Allow an authenticated user to join a university workspace using a student invite code."""
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User session required to redeem an invite code.",
        )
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
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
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
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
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
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        return InviteCodeOut(
            id=inv.id,
            workspace_id=inv.workspace_id,
            code=inv.code,
            role=inv.role,
            program=inv.program,
            semester=inv.semester,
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
