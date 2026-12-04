"""文件上传路由（2026-12-04 新增）：课程封面图上传。

仅教师/管理员可用。文件落盘到 backend/uploads/covers/，由 main.py 的
StaticFiles 挂载在 /api/uploads 下对外提供（走既有 /api 转发，无需改部署层）。
只校验扩展名与大小（课程项目口径，不做内容级图片审查），随机文件名防撞名与路径穿越。
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..security import require_roles

router = APIRouter(prefix="/api/upload", tags=["上传"])

# 上传根目录：backend/uploads（本文件位于 backend/app/routers/，向上三级到 backend/）
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"
COVER_DIR = UPLOAD_ROOT / "covers"
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 5 * 1024 * 1024

# 封面上传仅管理侧可用：学生没有维护课程的场景
manager_only = require_roles("teacher", "admin")


@router.post("/cover")
async def upload_cover(file: UploadFile = File(...), _user=Depends(manager_only)):
    """接收一张封面图，保存后返回可直接写入课程 cover_url 的地址。"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "只支持 jpg / png / webp 图片")
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件为空")
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "图片不能超过 5MB")
    COVER_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (COVER_DIR / name).write_bytes(data)
    return {"url": f"/api/uploads/covers/{name}"}
