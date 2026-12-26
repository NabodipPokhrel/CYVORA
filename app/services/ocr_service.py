"""Local Tesseract, with bundled English/Nepali models. Never save user uploads."""
import base64
import binascii
from pathlib import Path
from io import BytesIO
import threading
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import APP_DIR

MODEL_DIR = APP_DIR / "data" / "tessdata"
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 12_000_000
OCR_SLOTS = threading.BoundedSemaphore(2)


def ocr_image(encoded, language="eng+nep"):
    if language not in ("eng","nep","eng+nep"):
        raise ValueError("Choose English, Nepali, or both.")
    if not isinstance(encoded,str) or len(encoded) > ((MAX_BYTES+2)//3)*4:
        raise ValueError("Screenshot must be under 5 MB.")
    try:
        data=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):
        raise ValueError("Screenshot is not valid image data.") from None
    if not data or len(data)>MAX_BYTES:
        raise ValueError("Screenshot must be a PNG or JPEG under 5 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in ("PNG","JPEG") or image.width*image.height>MAX_PIXELS:
                    raise ValueError("Only PNG/JPEG screenshots up to 12 megapixels are supported.")
                if getattr(image,"is_animated",False):
                    raise ValueError("Animated images are not supported.")
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1800,1800),Image.Resampling.LANCZOS)
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError):
        raise ValueError("Unable to decode a valid PNG or JPEG screenshot.") from None
    if not OCR_SLOTS.acquire(blocking=False):
        raise RuntimeError("Screenshot engine is busy. Try again.")
    try:
        try:
            import tesserocr
            with tesserocr.PyTessBaseAPI(
                path=str(MODEL_DIR), lang=language, psm=tesserocr.PSM.SPARSE_TEXT,
                oem=tesserocr.OEM.LSTM_ONLY
            ) as api:
                api.SetImage(image)
                text=api.GetUTF8Text().strip()[:4000]
                confidence=api.MeanTextConf()
            return text, confidence
        except (ImportError,OSError,RuntimeError):
            raise RuntimeError("Local OCR engine could not initialize. Reinstall the bundled requirements and check the tessdata directory.") from None
    finally:
        OCR_SLOTS.release()
