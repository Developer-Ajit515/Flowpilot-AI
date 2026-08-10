import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import MessageResponse, Page
from app.schemas.project import (
    ProjectAIAnalysis,
    ProjectCreate,
    ProjectHealthOut,
    ProjectOut,
    ProjectUpdate,
)
from app.services import project_service

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_out(db: Session, projects: list) -> list[ProjectOut]:
    counts = project_service.task_counts(db, [p.id for p in projects])
    outs = []
    for project in projects:
        out = ProjectOut.model_validate(project)
        out.task_counts = counts.get(project.id, {})
        outs.append(out)
    return outs


@router.get("", response_model=Page[ProjectOut])
def list_projects(
    search: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    projects, total = project_service.list_projects(
        db,
        membership,
        search=search,
        status=status,
        client_id=client_id,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(items=_to_out(db, projects), total=total, page=page, page_size=page_size)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    data: ProjectCreate,
    membership: Membership = Depends(require_permission(Permission.PROJECTS_WRITE)),
    db: Session = Depends(get_db),
):
    project = project_service.create_project(db, membership, data)
    return _to_out(db, [project])[0]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    project = project_service.get_project(db, membership, project_id)
    return _to_out(db, [project])[0]


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: uuid.UUID,
    data: ProjectUpdate,
    membership: Membership = Depends(require_permission(Permission.PROJECTS_WRITE)),
    db: Session = Depends(get_db),
):
    project = project_service.update_project(db, membership, project_id, data)
    return _to_out(db, [project])[0]


@router.delete("/{project_id}", response_model=MessageResponse)
def archive_project(
    project_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.PROJECTS_WRITE)),
    db: Session = Depends(get_db),
):
    project_service.archive_project(db, membership, project_id)
    return MessageResponse(message="Project archived")


class AddMemberRequest(BaseModel):
    user_id: uuid.UUID


@router.post("/{project_id}/members", response_model=MessageResponse, status_code=201)
def add_member(
    project_id: uuid.UUID,
    data: AddMemberRequest,
    membership: Membership = Depends(require_permission(Permission.PROJECTS_WRITE)),
    db: Session = Depends(get_db),
):
    project_service.add_member(db, membership, project_id, data.user_id)
    return MessageResponse(message="Member added")


@router.get("/{project_id}/health", response_model=ProjectHealthOut)
def project_health(
    project_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    project = project_service.get_project(db, membership, project_id)
    return ProjectHealthOut.model_validate(project_service.recompute_health(db, project))


@router.post("/{project_id}/analyze", response_model=ProjectAIAnalysis)
def analyze_project(
    project_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.project_analysis import analyze_project as ai_analyze

    project = project_service.get_project(db, membership, project_id)
    project_service.recompute_health(db, project)
    return ai_analyze(db, membership, project)
