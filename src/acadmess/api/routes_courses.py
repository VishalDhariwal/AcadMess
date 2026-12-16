"""Admin REST endpoints for subjects, semester curriculum offerings, units, and outlines."""

import uuid

from fastapi import APIRouter, HTTPException, Response, status

from acadmess.api.deps import AdminApiDep
from acadmess.api.schemas import (
    SemesterCourseCreate,
    SemesterCourseOut,
    SemesterCourseUpdate,
    SubjectCreate,
    SubjectOut,
    UnitCreate,
    UnitOut,
)
from acadmess.retrieval.models import CourseOutline

router = APIRouter(prefix="/api", tags=["courses"])


@router.get("/subjects", response_model=list[SubjectOut])
def list_subjects(
    container: AdminApiDep,
    term: str | None = None,
    university: str | None = None,
) -> list[SubjectOut]:
    with container.session_provider() as session:
        subjects = container.course_service.list_subjects(
            session, term=term, university=university
        )
        return [
            SubjectOut(
                id=s.id,
                university=s.university or "Default",
                code=s.code,
                name=s.name,
                term=s.term,
                description=s.description,
                aliases=s.aliases,
            )
            for s in subjects
        ]


@router.post("/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    container: AdminApiDep,
) -> SubjectOut:
    with container.session_provider() as session:
        try:
            subj = container.course_service.create_subject(
                session,
                code=payload.code,
                name=payload.name,
                university=payload.university,
                term=payload.term,
                description=payload.description,
                aliases=payload.aliases,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return SubjectOut(
            id=subj.id,
            university=subj.university or "Default",
            code=subj.code,
            name=subj.name,
            term=subj.term,
            description=subj.description,
            aliases=subj.aliases,
        )


@router.get("/curriculum", response_model=list[SemesterCourseOut])
def list_curriculum(
    container: AdminApiDep,
    university: str | None = None,
    program: str | None = None,
    semester: int | None = None,
) -> list[SemesterCourseOut]:
    with container.session_provider() as session:
        rows = container.course_service.list_semester_courses(
            session, university=university, program=program, semester=semester
        )
        return [
            SemesterCourseOut(
                id=row.id,
                university=row.university,
                program=row.program,
                semester=row.semester,
                subject_id=row.subject_id,
                subject_code=row.subject.code,
                subject_name=row.subject.name,
                is_elective=row.is_elective,
                elective_group=row.elective_group,
            )
            for row in rows
        ]


@router.post(
    "/curriculum",
    response_model=SemesterCourseOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_curriculum(
    payload: SemesterCourseCreate,
    container: AdminApiDep,
) -> SemesterCourseOut:
    with container.session_provider() as session:
        try:
            offering = container.course_service.assign_semester_course(
                session,
                university=payload.university,
                program=payload.program,
                semester=payload.semester,
                subject_code=payload.subject_code,
                is_elective=payload.is_elective,
                elective_group=payload.elective_group,
            )
        except ValueError as exc:
            msg = str(exc)
            code_status = (
                status.HTTP_404_NOT_FOUND
                if "not found" in msg.lower()
                else status.HTTP_400_BAD_REQUEST
            )
            raise HTTPException(status_code=code_status, detail=msg) from exc
        return SemesterCourseOut(
            id=offering.id,
            university=offering.university,
            program=offering.program,
            semester=offering.semester,
            subject_id=offering.subject_id,
            subject_code=offering.subject.code,
            subject_name=offering.subject.name,
            is_elective=offering.is_elective,
            elective_group=offering.elective_group,
        )


@router.patch("/curriculum/{offering_id}", response_model=SemesterCourseOut)
def update_curriculum(
    offering_id: uuid.UUID,
    payload: SemesterCourseUpdate,
    container: AdminApiDep,
) -> SemesterCourseOut:
    with container.session_provider() as session:
        try:
            offering = container.course_service.update_semester_course(
                session,
                offering_id,
                is_elective=payload.is_elective,
                elective_group=payload.elective_group,
                update_elective_group="elective_group" in payload.model_fields_set,
                semester=payload.semester,
            )
        except ValueError as exc:
            msg = str(exc)
            code_status = (
                status.HTTP_404_NOT_FOUND
                if "not found" in msg.lower()
                else status.HTTP_400_BAD_REQUEST
            )
            raise HTTPException(status_code=code_status, detail=msg) from exc
        return SemesterCourseOut(
            id=offering.id,
            university=offering.university,
            program=offering.program,
            semester=offering.semester,
            subject_id=offering.subject_id,
            subject_code=offering.subject.code,
            subject_name=offering.subject.name,
            is_elective=offering.is_elective,
            elective_group=offering.elective_group,
        )


@router.delete("/curriculum/{offering_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_curriculum(
    offering_id: uuid.UUID,
    container: AdminApiDep,
) -> Response:
    with container.session_provider() as session:
        try:
            container.course_service.delete_semester_course(session, offering_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
            ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/subjects/{code}/units",
    response_model=UnitOut,
    status_code=status.HTTP_201_CREATED,
)
def create_unit(
    code: str,
    payload: UnitCreate,
    container: AdminApiDep,
    university: str | None = None,
) -> UnitOut:
    with container.session_provider() as session:
        try:
            unit = container.course_service.create_unit(
                session,
                subject_code=code,
                unit_order=payload.unit_order,
                title=payload.title,
                summary=payload.summary,
                university=university,
            )
        except ValueError as exc:
            msg = str(exc)
            code_status = (
                status.HTTP_404_NOT_FOUND
                if "not found" in msg.lower()
                else status.HTTP_409_CONFLICT
            )
            raise HTTPException(status_code=code_status, detail=msg) from exc
        return UnitOut(
            id=unit.id,
            subject_id=unit.subject_id,
            unit_order=unit.unit_order,
            title=unit.title,
            summary=unit.summary,
        )


@router.get("/subjects/{code}/outline", response_model=CourseOutline)
def get_course_outline(
    code: str,
    container: AdminApiDep,
) -> CourseOutline:
    with container.session_provider() as session:
        try:
            return container.context_service.get_course_outline(session, subject_code=code)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
