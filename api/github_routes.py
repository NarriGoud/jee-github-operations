from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.github_service import GitHubService, GitHubOperationError
from services.git_service import GitOperationError
from services.baseline_service import BaselineService


router = APIRouter(prefix="/github", tags=["GitHub Operations"])
github_service = GitHubService()
baseline_service = BaselineService()


class RepositoryRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)


class BaselineRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    ref: str = Field(min_length=1, max_length=255)


class CreateBaselineWorktreeRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    repository_workspace: str = Field(min_length=1, max_length=64)
    ref: str = Field(min_length=1, max_length=255)
    worktree_name: str = Field(min_length=1, max_length=64)
    branch_name: str = Field(min_length=1, max_length=255)


class VerifyBaselineRequest(BaseModel):
    worktree_name: str = Field(min_length=1, max_length=64)


class CreateTaskWorktreeRequest(BaseModel):
    baseline_worktree_name: str = Field(min_length=1, max_length=64)
    task_worktree_name: str = Field(min_length=1, max_length=64)
    branch_name: str = Field(min_length=1, max_length=255)


class CleanupTaskWorktreeRequest(BaseModel):
    repository_workspace: str = Field(min_length=1, max_length=64)
    task_worktree_name: str = Field(min_length=1, max_length=64)


def execute_operation(operation):
    try:
        result = operation()
        return {
            "success": result.success,
            "output": result.output,
            "error": result.error,
        }
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/auth/status")
def authentication_status():
    return execute_operation(github_service.check_authentication)


@router.post("/auth/repository-access")
def repository_access(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.check_repository_access(request.repository)
    )


@router.post("/repository")
def repository_metadata(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.get_repository(request.repository)
    )


@router.post("/releases")
def repository_releases(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.list_releases(request.repository)
    )


@router.post("/tags")
def repository_tags(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.list_tags(request.repository)
    )


@router.post("/branches")
def repository_branches(request: RepositoryRequest):
    return execute_operation(
        lambda: github_service.list_branches(request.repository)
    )


@router.post("/commit")
def commit_details(request: BaselineRequest):
    return execute_operation(
        lambda: github_service.get_commit_details(
            request.repository, request.ref
        )
    )


@router.post("/baseline/resolve")
def resolve_baseline(request: BaselineRequest):
    return execute_operation(
        lambda: github_service.resolve_ref(request.repository, request.ref)
    )


@router.post("/baseline/create-worktree")
def create_baseline_worktree(request: CreateBaselineWorktreeRequest):
    try:
        return baseline_service.create_baseline_worktree(
            repository=request.repository,
            repository_workspace=request.repository_workspace,
            ref=request.ref,
            worktree_name=request.worktree_name,
            branch_name=request.branch_name,
        )
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/baseline/{worktree_name}")
def get_baseline(worktree_name: str):
    try:
        return baseline_service.get_baseline(worktree_name)
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/baseline/verify")
def verify_baseline(request: VerifyBaselineRequest):
    try:
        return baseline_service.verify_baseline(request.worktree_name)
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/baselines/verify")
def verify_all_baselines():
    return baseline_service.verify_all_baselines()


@router.get("/baselines")
def list_baselines():
    return baseline_service.list_baselines()


@router.delete("/baseline/{worktree_name}")
def delete_baseline(worktree_name: str):
    try:
        return baseline_service.delete_baseline(worktree_name)
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/baseline/task-worktree")
def create_task_worktree(request: CreateTaskWorktreeRequest):
    try:
        return baseline_service.create_task_worktree(
            baseline_worktree_name=request.baseline_worktree_name,
            task_worktree_name=request.task_worktree_name,
            branch_name=request.branch_name,
        )
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/baseline/task-worktree/cleanup")
def cleanup_task_worktree(request: CleanupTaskWorktreeRequest):
    try:
        return baseline_service.cleanup_task_worktree(
            repository_workspace=request.repository_workspace,
            task_worktree_name=request.task_worktree_name,
        )
    except (GitHubOperationError, GitOperationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
