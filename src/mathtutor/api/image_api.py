"""Authenticated local image upload/read/delete; no remote URL ingestion."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from mathtutor.api.auth_deps import require_student_owner
from mathtutor.api.product_state import get_product_state
from mathtutor.api.upload_limits import read_upload_limited
from mathtutor.infrastructure.generative_gateway import ModelRole
from mathtutor.infrastructure.vision import supports_vision
from mathtutor.repositories.image_repository import MAX_IMAGE_BYTES

router = APIRouter(prefix="/api/v2/math-tutor")


@router.get("/image-capabilities")
async def capabilities(owner=Depends(require_student_owner)):
    provider = get_product_state().gateway.provider_for(ModelRole.TUTOR_WRITER)
    return {"vision": await supports_vision(provider), "provider": getattr(provider, "provider_id", ""), "model": getattr(provider, "model", "")}


@router.post("/images", status_code=201)
async def upload(file: UploadFile = File(...), owner=Depends(require_student_owner)):
    try:
        data = await read_upload_limited(file, MAX_IMAGE_BYTES)
        return await get_product_state().images.put(owner.student_id, data, file.content_type, file.filename)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    finally:
        await file.close()


@router.get("/images/{image_id}")
async def read(image_id: str, owner=Depends(require_student_owner)):
    row = await get_product_state().images.get(owner.student_id, image_id)
    if row is None:
        raise HTTPException(404, "图片不存在或无权访问")
    return Response(row["data"], media_type=row["mime_type"], headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/images/{image_id}", status_code=204)
async def remove(image_id: str, owner=Depends(require_student_owner)):
    await get_product_state().images.remove(owner.student_id, image_id)
    return Response(status_code=204)


@router.post("/image-transcription")
async def transcribe(file: UploadFile = File(...), owner=Depends(require_student_owner)):
    """Transient recognition on the paired backend. Never call a cloud gateway."""
    from mathtutor.infrastructure.local_ocr import recognize
    from mathtutor.repositories.image_repository import validate_image

    data = await read_upload_limited(file, MAX_IMAGE_BYTES)
    try:
        validate_image(data, file.content_type)
        return await recognize(data)
    except ValueError:
        raise HTTPException(400, "请重新裁剪图片。识别选区须为 1600 万像素以内的有效 PNG。") from None
    except (RuntimeError, OSError) as exc:
        detail = str(exc) if isinstance(exc, RuntimeError) else "本机识别不可用，请手动录入。"
        raise HTTPException(503, detail) from None
