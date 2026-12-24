from fastapi import APIRouter, UploadFile
from PIL import Image, ImageOps

from ..errors import api_error
from ..schemas import OCRResult
from ..services.ocr_service import process_images

router = APIRouter(prefix="/api/ocr", tags=["ocr"])


@router.post("/extract", response_model=OCRResult)
async def extract_book_data(files: list[UploadFile]):
    if not files:
        raise api_error(400, "ocr_no_files")

    images: list[Image.Image] = []
    for f in files:
        if f.content_type and not f.content_type.startswith("image/"):
            raise api_error(400, "ocr_not_image", filename=f.filename or "")
        try:
            img = Image.open(f.file)
            # Phone cameras store rotation as an EXIF flag; apply it so OCR sees upright text.
            img = ImageOps.exif_transpose(img)
            images.append(img)
        except Exception:
            raise api_error(400, "ocr_unreadable", filename=f.filename or "")

    result = process_images(images)
    return result
