
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.github_service import (
    GitHubService,
    GitHubOperationError,
)
from services.git_service import GitOperationError
from services.baseline_service import BaselineService


router = APIRouter(
    prefix="/github",
    tags=["GitHub Operations"],
)

github_service = GitHubService()
baseline_service = BaselineService()


# --------------------------------------------------
# Request Models
# --------------------------------------------------

class RepositoryRequest(BaseModel):
    repository: str = Field(
        min_length=3,
        max_length=200,
        examples=["owner/repository"],
    )


class BaselineRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    ref: str = Field(min_length=1, max_length=255)


class CreateBaselineWorktreeRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)

    repository_workspace: str = Field(
        min_length=1,
        max_length=64,
    )

    ref: str = Field(
        min_length=1,
        max_length=255,
    )

    worktree_name: str = Field(
        min_length=1,
        max_length=64,
    )

    branch_name: str = Field(
        min_length=1,
        max_length=255,
    )


# --------------------------------------------------
# Response Handling
# --------------------------------------------------

def execute_operation(operation):
    try:
        result = operation()

        return {
            "success": result.success,
            "output": result.output,
            "error": result.error,
        }

    except GitHubOperationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


# --------------------------------------------------
# Authentication
# --------------------------------------------------

@router.get("/auth/status")
def authentication_status():
    return execute_operation(
        github_service.check_authentication
    )


# --------------------------------------------------
# Repository Metadata
# --------------------------------------------------

@router.post("/repository")
def repository_metadata(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.get_repository(
            request.repository
        )
    )


# --------------------------------------------------
# Releases
# --------------------------------------------------

@router.post("/releases")
def repository_releases(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.list_releases(
            request.repository
        )
    )


# --------------------------------------------------
# Tags
# --------------------------------------------------

@router.post("/tags")
def repository_tags(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.list_tags(
            request.repository
        )
    )


# --------------------------------------------------
# Baseline SHA Resolution
# --------------------------------------------------

@router.post("/baseline/resolve")
def resolve_baseline(request: BaselineRequest):
    return execute_operation(
        lambda: github_service.resolve_ref(
            request.repository,
            request.ref,
        )
    )


# --------------------------------------------------
# Baseline Worktree Creation
# --------------------------------------------------

@router.post("/baseline/create-worktree")
def create_baseline_worktree(
    request: CreateBaselineWorktreeRequest,
):
    try:
        return baseline_service.create_baseline_worktree(
            repository=request.repository,
            repository_workspace=request.repository_workspace,
            ref=request.ref,
            worktree_name=request.worktree_name,
            branch_name=request.branch_name,
        )

    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
