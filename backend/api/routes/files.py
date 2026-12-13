"""File upload endpoints."""

import re
import uuid

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from backend.api.deps import SessionFactoryDep, SettingsDep, StorageDep
from backend.api.models import StoredFile
from backend.api.schemas import FileOut

router = APIRouter()


def safe_filename(name: str) -> str:
    """Keep only the base name and a conservative character set."""
    base = re.split(r"[\\/]", name)[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".")
    return (cleaned or "upload")[:100]


@router.post("/files", response_model=FileOut, status_code=201)
def upload_file(
    file: UploadFile,
    factory: SessionFactoryDep,
    storage: StorageDep,
    settings: SettingsDep,
) -> StoredFile:
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="file too large")
    filename = safe_filename(file.filename or "upload")
    key = storage.save(f"{uuid.uuid4().hex}-{filename}", data, file.content_type)
    with factory() as db:
        row = StoredFile(filename=filename, storage_key=key, size_bytes=len(data))
        db.add(row)
        db.commit()
        return row


@router.get("/files", response_model=list[FileOut])
def list_files(factory: SessionFactoryDep) -> list[StoredFile]:
    with factory() as db:
        return list(db.scalars(select(StoredFile).order_by(StoredFile.id.desc()).limit(100)))
