# JEE GitHub Operations

[![Docker Image](https://img.shields.io/docker/v/narendra6302/jee-github-operations?label=Docker%20Hub&sort=semver)](https://hub.docker.com/r/narendra6302/jee-github-operations)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**JEE GitHub Operations** is a lightweight Git and GitHub operations service built with **FastAPI**, **Git**, and the **GitHub CLI (`gh`)**. It provides an HTTP API for the Jarvis Evolution Engine (JEE) to manage repositories, inspect Git state, create isolated worktrees, and manage verified baselines.

The project is open source under the MIT License. It may also be useful to developers building agentic coding systems, automated development workflows, or tools that need controlled Git/GitHub operations through an API.

- **GitHub repository:** https://github.com/NarriGoud/jee-github-operations
- **Docker Hub:** https://hub.docker.com/r/narendra6302/jee-github-operations
- **Published image:** `narendra6302/jee-github-operations:0.1.4`

## What it can do

### Git operations

- Clone and fetch repositories.
- Inspect repository status.
- Work with branches and commits.
- List local and remote branches.
- Inspect a repository's Git worktree inventory.
- Create and remove linked worktrees with safety checks.
- Commit and push changes through the Git operations layer.

### GitHub operations

- Use GitHub CLI (`gh`) for authenticated GitHub operations.
- Check authenticated access to a repository.
- List remote branches.
- Retrieve commit details.
- Support repository, release, pull-request, and review-status workflows through the GitHub operations layer.

### Baseline and task-worktree management

- Retrieve a registered baseline manifest.
- Verify registered baselines, including bulk verification.
- Create task worktrees from verified baselines.
- Inspect task worktree inventory.
- Safely clean up registered task worktrees.
- Safely delete a baseline worktree and its manifest.

Baseline manifests are stored under `workspaces/baselines/`. Task worktree manifests are stored under `workspaces/tasks/`.

## API routes

The following routes are available in the current implementation.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/github/auth/repository-access` | Check authenticated access to a repository |
| `POST` | `/github/branches` | List remote branches |
| `POST` | `/github/commit` | Retrieve commit details |
| `GET` | `/github/baseline/{worktree_name}` | Get a baseline manifest |
| `POST` | `/github/baselines/verify` | Verify registered baselines |
| `DELETE` | `/github/baseline/{worktree_name}` | Delete a registered baseline |
| `POST` | `/github/baseline/task-worktree` | Create a task worktree from a baseline |
| `POST` | `/github/baseline/task-worktree/cleanup` | Clean up a registered task worktree |
| `GET` | `/git/{name}/branches` | List local and remote branches |
| `GET` | `/git/{name}/worktrees` | Inspect repository worktrees |

The service also exposes `GET /health` for a basic health check.

Interactive API documentation is available at `/docs` when the service is running.

## Safety behavior

- Baseline and task-worktree cleanup refuses dirty or untracked worktrees.
- The primary repository clone cannot be removed through the linked-worktree cleanup operation.
- Locked or prunable worktrees are not automatically removed.
- Branches are preserved when a worktree is cleaned up.
- A task worktree must have a service-created task manifest before cleanup.
- A baseline manifest is removed only after Git successfully removes its worktree.
- GitHub credentials are supplied at runtime and must not be baked into the Docker image.

These safeguards reduce accidental cleanup of work in progress. They do not replace access controls, review, backups, or operator approval.

## Docker

The published image is available on Docker Hub:

**[`narendra6302/jee-github-operations`](https://hub.docker.com/r/narendra6302/jee-github-operations)**

Pull the published version:

```bash
docker pull narendra6302/jee-github-operations:0.1.4
```

Use a versioned tag when deploying:

```text
narendra6302/jee-github-operations:0.1.4
```

The image includes the FastAPI service, Git, and GitHub CLI. The container runs as a non-root user. Repository workspaces and manifests should be kept on a persistent mounted volume rather than inside the disposable container layer.

Provide GitHub authentication securely at runtime. Do not add personal access tokens, `.env` files, or other credentials to the image or source repository.

> The published `0.1.4` image has been pushed to Docker Hub and its remote manifest has been verified. Configure runtime environment, workspace mounts, network exposure, and authentication according to your deployment environment before starting the container.

## Architecture

The service intentionally keeps its scope narrow:

- **FastAPI** provides the HTTP interface.
- **Git** performs local repository and worktree operations.
- **GitHub CLI (`gh`)** handles authenticated GitHub operations.
- **Persistent workspace storage** holds clones, worktrees, and baseline/task manifests.
- **JEE** coordinates when and why these operations are requested.

It is a focused operations component, not a separate agent runtime, job orchestration platform, or database-backed workflow engine.

## Validation

The implementation has been exercised through seven test phases covering API reliability, Git edge cases, baseline/worktree safety, security checks, GitHub API behavior, Docker/resource behavior, and a JEE-facing workflow.

Recorded validation included:

- Python compilation and API/OpenAPI checks.
- Git clone, fetch, status, branch, commit, and worktree operations.
- Baseline verification and task-worktree creation/cleanup.
- Protection of the primary repository during cleanup.
- Rejection of tested traversal and command-injection inputs.
- Runtime checks for non-root execution and writable persistent workspace mounting.
- A complete JEE-facing API workflow test.

The local integration tests used temporary repositories. Review and run the tests in your own environment before deploying or relying on the service in production.

## Open source

This project is released under the **MIT License**. See [LICENSE](LICENSE) for the full license text.

Contributions, bug reports, and practical improvements are welcome. If you build on this project for another agentic coding or development-automation workflow, feel free to open an issue or pull request.

## Project status

This project is being developed as a component of the Jarvis Evolution Engine. The published Docker image is version `0.1.4`. The source repository and image are versioned separately; check the GitHub repository and Docker Hub for the latest updates.
