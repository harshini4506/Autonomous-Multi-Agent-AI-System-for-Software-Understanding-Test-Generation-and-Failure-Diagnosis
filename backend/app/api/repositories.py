import os
import shutil
import uuid
import zipfile
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.config import settings
from backend.app.database.session import get_db
from backend.app.database.models import Repository, RepositoryFile
from backend.app.schemas.common import RepositoryResponse, RepositoryFileResponse, RepositoryImportGit
from backend.app.security.sandbox import SecuritySandbox

router = APIRouter(prefix="/repositories", tags=["Repositories"])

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
    if not file.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip repository archives are supported")

    repo_id = str(uuid.uuid4())
    repo_name = name or Path(file.filename).stem
    target_disk_dir = (settings.REPOS_DIR / repo_id).resolve()
    target_disk_dir.mkdir(parents=True, exist_ok=True)

    # Save temp zip
    temp_zip = settings.DATA_DIR / f"{repo_id}_upload.zip"
    try:
        content = await file.read()
        if len(content) > settings.MAX_REPO_ZIP_BYTES:
            max_size_mb = settings.MAX_REPO_ZIP_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=400,
                detail=f"ZIP archive exceeds max allowed size ({max_size_mb}MB)",
            )
        temp_zip.write_bytes(content)

        # Extract safely with Zip Slip traversal protection
        SecuritySandbox.extract_zip_safely(temp_zip, target_disk_dir)
    except ValueError as ve:
        shutil.rmtree(target_disk_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(ve))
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
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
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
            cmd = [
                "git", "clone", "-c", "core.longpaths=true", "--depth", "1",
                "-b", payload.branch or "main", git_url, str(clone_dir),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode != 0:
                shutil.rmtree(clone_dir, ignore_errors=True)
                cmd = [
                    "git", "clone", "-c", "core.longpaths=true", "--depth", "1",
                    git_url, str(clone_dir),
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                if res.returncode != 0:
                    raise HTTPException(status_code=400, detail=f"Git clone failed: {res.stderr.strip()}")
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

@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        # DELETE is idempotent so stale UI cards do not produce a misleading failure.
        return None

    # Remove files from disk
    disk_path = Path(repo.disk_path)
    if disk_path.exists():
        shutil.rmtree(disk_path, ignore_errors=True)

    await db.delete(repo)
    await db.commit()
    return None
