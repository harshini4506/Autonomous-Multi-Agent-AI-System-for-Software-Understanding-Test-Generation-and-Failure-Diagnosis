import hashlib
import os
import shutil
import stat
import uuid
import zipfile
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.config import settings
from backend.app.database.session import get_db
from backend.app.database.models import Repository, RepositoryFile
from backend.app.schemas.common import RepositoryResponse, RepositoryFileResponse, RepositoryImportGit
from backend.app.security.sandbox import SecuritySandbox

router = APIRouter(prefix="/repositories", tags=["Repositories"])

_IGNORED_PROJECT_DIRS = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "__macosx",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "venv",
}
_IGNORED_PROJECT_FILES = {".coverage", ".ds_store", "thumbs.db"}


def _project_root(path: Path) -> Path:
    entries = list(path.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and not entries[0].is_symlink():
        return entries[0]
    return path


def _project_manifest(path: Path) -> dict[str, str]:
    root = _project_root(path)
    manifest = {}
    for item in sorted(root.rglob("*")):
        relative_path = item.relative_to(root)
        if any(part.casefold() in _IGNORED_PROJECT_DIRS for part in relative_path.parts[:-1]):
            continue
        if item.is_dir():
            continue
        if item.name.casefold() in _IGNORED_PROJECT_FILES or item.suffix.casefold() == ".pyc":
            continue

        digest = hashlib.sha256()
        if item.is_symlink():
            digest.update(os.readlink(item).encode("utf-8"))
        elif item.is_file():
            with item.open("rb") as content:
                for chunk in iter(lambda: content.read(1024 * 1024), b""):
                    digest.update(chunk)
        else:
            continue
        manifest[relative_path.as_posix()] = digest.hexdigest()
    return manifest


def _remove_readonly_file(function, path, error):
    if not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE)
    function(path)


def _clone_git_repository(git_url: str, branch: str, clone_dir: Path) -> None:
    command = [
        "git", "clone", "-c", "core.longpaths=true", "--depth", "1",
        "-b", branch, git_url, str(clone_dir),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode == 0:
        return

    shutil.rmtree(clone_dir, ignore_errors=True)
    command = [
        "git", "clone", "-c", "core.longpaths=true", "--depth", "1",
        git_url, str(clone_dir),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise HTTPException(
            status_code=400,
            detail=f"Git clone failed: {result.stderr.strip()}",
        )


@router.get("", response_model=List[RepositoryResponse])
async def list_repositories(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Repository).order_by(Repository.created_at.desc()))
    return list(result.scalars().all())

@router.get("/{repo_id}", response_model=RepositoryResponse)
async def get_repository(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo

@router.post("/upload", response_model=RepositoryResponse)
async def upload_repository_zip(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(""),
    db: AsyncSession = Depends(get_db)
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip repository archives are supported")

    repo_id = str(uuid.uuid4())
    repo_name = name or Path(file.filename).stem
    target_disk_dir = (settings.REPOS_DIR / repo_id).resolve()
    target_disk_dir.mkdir(parents=True, exist_ok=True)

    # Save temp zip
    temp_zip = settings.DATA_DIR / f"{repo_id}_upload.zip"
    try:
        archive_size = 0
        with temp_zip.open("wb") as archive:
            while chunk := await file.read(1024 * 1024):
                archive_size += len(chunk)
                if archive_size > settings.MAX_REPO_ZIP_BYTES:
                    max_size_mb = settings.MAX_REPO_ZIP_BYTES // (1024 * 1024)
                    raise HTTPException(
                        status_code=400,
                        detail=f"ZIP archive exceeds max allowed size ({max_size_mb}MB)",
                    )
                archive.write(chunk)

        # Extract safely with Zip Slip traversal protection
        extracted_files = SecuritySandbox.extract_zip_safely(
            temp_zip, target_disk_dir
        )
        if not extracted_files:
            raise HTTPException(
                status_code=400,
                detail="The ZIP archive does not contain any project files.",
            )
    except (ValueError, zipfile.BadZipFile) as exc:
        shutil.rmtree(target_disk_dir, onexc=_remove_readonly_file)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        shutil.rmtree(target_disk_dir, onexc=_remove_readonly_file)
        raise
    except OSError as exc:
        shutil.rmtree(target_disk_dir, onexc=_remove_readonly_file)
        raise HTTPException(
            status_code=400, detail=f"Could not read or extract the ZIP archive: {exc}"
        ) from exc
    finally:
        if temp_zip.exists():
            temp_zip.unlink(missing_ok=True)

    # Detect top-level subdirectory inside zip if archive had a single root folder
    entries = list(target_disk_dir.iterdir())
    actual_dir = target_disk_dir
    if len(entries) == 1 and entries[0].is_dir():
        actual_dir = entries[0]

    repo = Repository(
        id=repo_id,
        name=repo_name,
        description=description or f"Uploaded archive {file.filename}",
        source_type="zip",
        source_url="",
        disk_path=str(actual_dir),
        primary_language="Python",
        status="UPLOADED"
    )
    try:
        db.add(repo)
        await db.commit()
        await db.refresh(repo)
    except Exception:
        await db.rollback()
        shutil.rmtree(target_disk_dir, onexc=_remove_readonly_file)
        raise
    return repo

@router.post("/import-git", response_model=RepositoryResponse)
async def import_git_repository(
    payload: RepositoryImportGit,
    db: AsyncSession = Depends(get_db)
):
    git_url = payload.git_url.strip()
    if not git_url.startswith(("http://", "https://", "git://")):
        raise HTTPException(status_code=400, detail="Invalid Git URL protocol. Must be HTTP/HTTPS.")

    repo_id = str(uuid.uuid4())
    target_disk_dir = (settings.REPOS_DIR / repo_id).resolve()

    try:
        # Clone from a short temporary path to avoid Git for Windows' GIT_DIR limit.
        with tempfile.TemporaryDirectory(prefix="repo-clone-") as temp_dir:
            clone_dir = Path(temp_dir) / "repository"
            _clone_git_repository(git_url, payload.branch or "main", clone_dir)
            target_disk_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(clone_dir), str(target_disk_dir))
    except HTTPException:
        shutil.rmtree(target_disk_dir, ignore_errors=True)
        raise
    except subprocess.TimeoutExpired:
        shutil.rmtree(target_disk_dir, ignore_errors=True)
        raise HTTPException(status_code=408, detail="Git clone operation timed out")
    except Exception as e:
        shutil.rmtree(target_disk_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to clone repository: {str(e)}")

    repo = Repository(
        id=repo_id,
        name=payload.name,
        description=f"Imported from {git_url}",
        source_type="git",
        source_url=git_url,
        disk_path=str(target_disk_dir),
        primary_language="Python",
        status="UPLOADED"
    )
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
    return repo


@router.post("/import-pair", response_model=RepositoryResponse)
async def import_repository_pair(
    file: UploadFile = File(...),
    git_url: str = Form(...),
    name: Optional[str] = Form(None),
    branch: str = Form("main"),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip repository archives are supported.")

    git_url = git_url.strip()
    if not git_url.startswith(("http://", "https://", "git://")):
        raise HTTPException(status_code=400, detail="Invalid Git URL protocol. Must be HTTP/HTTPS.")

    repo_id = str(uuid.uuid4())
    target_disk_dir = (settings.REPOS_DIR / repo_id).resolve()
    with tempfile.TemporaryDirectory(prefix="repo-pair-") as temp_dir:
        temp_root = Path(temp_dir)
        archive_path = temp_root / "repository.zip"
        archive_size = 0
        with archive_path.open("wb") as archive:
            while chunk := await file.read(1024 * 1024):
                archive_size += len(chunk)
                if archive_size > settings.MAX_REPO_ZIP_BYTES:
                    max_size_mb = settings.MAX_REPO_ZIP_BYTES // (1024 * 1024)
                    raise HTTPException(
                        status_code=400,
                        detail=f"ZIP archive exceeds max allowed size ({max_size_mb}MB).",
                    )
                archive.write(chunk)

        extracted_dir = temp_root / "archive"
        try:
            SecuritySandbox.extract_zip_safely(archive_path, extracted_dir)
        except (ValueError, zipfile.BadZipFile) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        git_dir = temp_root / "git"
        try:
            _clone_git_repository(git_url, branch or "main", git_dir)
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(status_code=408, detail="Git clone operation timed out.") from exc

        archive_manifest = _project_manifest(extracted_dir)
        git_manifest = _project_manifest(git_dir)
        if not archive_manifest or not git_manifest:
            raise HTTPException(
                status_code=400,
                detail="Both sources must contain project files before they can be compared.",
            )
        if archive_manifest != git_manifest:
            raise HTTPException(
                status_code=409,
                detail=(
                    "The ZIP archive and Git repository contain different project files "
                    "or content. They appear to be different projects; import one project at a time."
                ),
            )

        archive_root = _project_root(extracted_dir)
        disk_path = target_disk_dir
        target_disk_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(archive_root), str(target_disk_dir))
        repo = Repository(
            id=repo_id,
            name=name or Path(file.filename).stem,
            description=f"Uploaded archive {file.filename}; verified against {git_url}",
            source_type="zip",
            source_url=git_url,
            disk_path=str(disk_path),
            primary_language="Python",
            status="UPLOADED",
        )
        try:
            db.add(repo)
            await db.commit()
            await db.refresh(repo)
        except Exception:
            await db.rollback()
            shutil.rmtree(target_disk_dir, ignore_errors=True)
            raise
        return repo

@router.get("/{repo_id}/files", response_model=List[RepositoryFileResponse])
async def list_repository_files(repo_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RepositoryFile).where(RepositoryFile.repository_id == repo_id))
    return list(result.scalars().all())

@router.get("/{repo_id}/files/{file_id}", response_model=RepositoryFileResponse)
async def get_repository_file(repo_id: str, file_id: str, db: AsyncSession = Depends(get_db)):
    rf = await db.get(RepositoryFile, file_id)
    if not rf or rf.repository_id != repo_id:
        raise HTTPException(status_code=404, detail="File not found")

    repo = await db.get(Repository, repo_id)
    file_content = ""
    if repo:
        disk_file = Path(repo.disk_path) / rf.relative_path
        if disk_file.exists():
            file_content = disk_file.read_text(encoding="utf-8", errors="replace")

    res_dict = RepositoryFileResponse.from_orm(rf).dict()
    res_dict["content"] = file_content
    return res_dict

@router.delete("/{repo_id}")
async def delete_repository(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        # DELETE is idempotent so stale UI cards do not produce a misleading failure.
        return {"repository_deleted": False, "storage_deleted": False}

    repository_root = settings.REPOS_DIR.resolve()
    disk_path = Path(repo.disk_path).resolve()
    storage_is_managed = disk_path != repository_root and SecuritySandbox.is_safe_subpath(
        repository_root, disk_path
    )

    if storage_is_managed and disk_path.exists():
        shutil.rmtree(disk_path, onexc=_remove_readonly_file)
    await db.delete(repo)
    await db.commit()
    return {"repository_deleted": True, "storage_deleted": storage_is_managed}
