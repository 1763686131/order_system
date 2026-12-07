"""Store delivery receipts using their original files."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from flask import current_app

from utils.runtime_paths import upload_directory


def receipt_file_path(image_url):
    if not image_url or not image_url.startswith("/uploads/"):
        return None
    root = Path(upload_directory()).resolve()
    path = root / image_url.removeprefix("/uploads/")
    try:
        resolved = path.resolve()
    except (OSError, ValueError, RuntimeError):
        return None
    return path if resolved != root and resolved.is_relative_to(root) else None


def remove_receipt_image(image_url):
    _remove_file(receipt_file_path(image_url))


def _remove_file(path):
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            current_app.logger.warning("Could not remove a receipt file", exc_info=True)


def replace_receipt_image(file, title, previous_url, save_url):
    """Write the original image, then replace the old file once the URL is committed."""
    extension = Path(file.filename).suffix.lower()
    if extension not in {
        ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif", ".heic",
        ".heif", ".tif", ".tiff", ".ico",
    }:
        extension = ".jpg"
    today = datetime.now().date().isoformat()
    image_url = f"/uploads/{today[:7]}/{title}_{today}_{uuid4().hex[:12]}{extension}"
    path = receipt_file_path(image_url)
    if path is None:
        raise OSError("Invalid receipt storage path")

    saved = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file.save(path)
        saved = save_url(image_url)
    finally:
        if not saved:
            _remove_file(path)

    if not saved:
        return None
    remove_receipt_image(previous_url)
    return image_url
