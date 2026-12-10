
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from services.git_service import (
    GitOperationError,
    git_service,
)


router = APIRouter(
    prefix="/git",
    tags=["Git Operations"],
)


# --------------------------------------------------
# Request models
# --------------------------------------------------

class CloneRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=2048)
    workspace_name: str = Field(min_length=1, max_length=64)


class WorktreeRequest(BaseModel):
    worktree_name: str = Field(min_length=1, max_length=64)
    branch_name: str = Field(min_length=1, max_length=255)
    base_ref: str = Field(min_length=1, max_length=255)


class CommitRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


# --------------------------------------------------
# Response model
# --------------------------------------------------

class GitOperationResponse(BaseModel):
    success: bool
    output: str = ""
    error: str = ""
    return_code: int = 0


# --------------------------------------------------
# Error handling
# --------------------------------------------------

def execute_operation(operation):
    try:
        result = operation()

        return GitOperationResponse(
            success=result.success,
            output=result.output,
            error=result.error,
            return_code=result.return_code,
        )

    except GitOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# --------------------------------------------------
# Repository operations
# --------------------------------------------------

@router.post(
    "/clone",
    response_model=GitOperationResponse,
)
def clone_repository(request: CloneRequest):
    return execute_operation(
        lambda: git_service.clone_repository(
            repository_url=request.repository_url,
            workspace_name=request.workspace_name,
        )
    )


@router.post(
    "/{name}/fetch",
    response_model=GitOperationResponse,
)
def fetch_repository(name: str):
    return execute_operation(
        lambda: git_service.fetch(name)
    )


@router.get(
    "/{name}/status",
    response_model=GitOperationResponse,
)
def repository_status(name: str):
    return execute_operation(
        lambda: git_service.status(name)
    )


@router.get(
    "/{name}/commit",
    response_model=GitOperationResponse,
)
def current_commit(name: str):
    return execute_operation(
        lambda: git_service.get_current_commit(name)
    )


# --------------------------------------------------
# Worktree operations
# --------------------------------------------------

@router.post(
    "/{name}/worktrees",
    response_model=GitOperationResponse,
)
def create_worktree(
    name: str,
    request: WorktreeRequest,
):
    return execute_operation(
        lambda: git_service.create_worktree(
            repository_name=name,
            worktree_name=request.worktree_name,
            branch_name=request.branch_name,
            base_ref=request.base_ref,
        )
    )


# --------------------------------------------------
# Commit and push operations
# --------------------------------------------------

@router.post(
    "/{name}/commit",
    response_model=GitOperationResponse,
)
def commit_changes(
    name: str,
    request: CommitRequest,
):
    return execute_operation(
        lambda: git_service.commit(
            workspace_name=name,
            message=request.message,
        )
    )


@router.post(
    "/{name}/push",
    response_model=GitOperationResponse,
)
def push_branch(name: str):
    return execute_operation(
        lambda: git_service.push(name)
    )
