# JEE GitHub Operations - updated files

Replace the matching files in your existing `github_operations` project:

- `services/git_service.py`
- `services/github_service.py`
- `services/baseline_service.py`
- `api/git_routes.py`
- `api/github_routes.py`

`main.py` is included unchanged for reference. No changes are required to `config.py` or `requirements.txt`.

## Added capabilities

### Baselines
- Get one baseline manifest
- Verify all registered baselines
- Safely delete a clean baseline worktree and its manifest
- Create task worktrees from a verified baseline
- Safely clean up registered task worktrees

### GitHub
- Check authenticated access to a repository
- List remote branches
- Get commit details

### Git
- List local and remote branches
- Inspect all Git worktrees for a repository
- Safely remove a clean linked worktree while protecting the primary clone

## New API routes

- `POST /github/auth/repository-access`
- `POST /github/branches`
- `POST /github/commit`
- `GET /github/baseline/{worktree_name}`
- `POST /github/baselines/verify`
- `DELETE /github/baseline/{worktree_name}`
- `POST /github/baseline/task-worktree`
- `POST /github/baseline/task-worktree/cleanup`
- `GET /git/{name}/branches`
- `GET /git/{name}/worktrees`

Task worktree manifests are stored under `workspaces/tasks/`. Baseline manifests remain under `workspaces/baselines/`.

## Safety behavior

- Baseline and task worktree cleanup refuses dirty or untracked worktrees.
- The primary repository clone cannot be removed through the worktree cleanup operation.
- Locked or prunable worktrees are not automatically removed.
- Branches are preserved after worktree cleanup.
- Task worktrees must have a service-created task manifest before cleanup.
- Baseline deletion removes its manifest only after Git successfully removes the worktree.

## Validation performed

- Python compilation passed for all five updated Python files.
- Local Git integration test passed for worktree inventory, clean worktree removal, and primary repository protection.
- Baseline integration test passed for verify, list, verify-all, task worktree creation/cleanup, baseline deletion, and preservation of the primary repository.

The integration tests used temporary local repositories. Run the API tests in your Windows project before deploying.
