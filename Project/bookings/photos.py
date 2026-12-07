import logging
import os
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from django.conf import settings
from PIL import Image

logger = logging.getLogger(__name__)


class InvalidPhoto(ValueError):
    pass


@dataclass(frozen=True)
class Photo:
    content: bytes
    content_type: str
    digest: str


def validate_photos(files):
    if len(files) > settings.BOOKING_PHOTO_MAX_COUNT:
        raise InvalidPhoto("품목별 사진 개수 제한을 초과했습니다.")
    return [validate_photo(upload) for upload in files]


def validate_photo(upload):
    if not 0 < upload.size <= settings.BOOKING_PHOTO_MAX_BYTES:
        raise InvalidPhoto("사진 용량을 확인해 주세요.")
    content = upload.read()
    try:
        with Image.open(BytesIO(content)) as image:
            image_format = image.format.lower()
            if image_format not in settings.BOOKING_PHOTO_FORMATS:
                raise InvalidPhoto("지원하지 않는 사진 형식입니다.")
            if image.width * image.height > 24_000_000:
                raise InvalidPhoto("사진 해상도 제한을 초과했습니다.")
            image.load()
    except (OSError, Image.DecompressionBombError, SyntaxError) as error:
        raise InvalidPhoto("읽을 수 있는 이미지 파일을 첨부해 주세요.") from error
    return Photo(content, f"image/{image_format}", sha256(content).hexdigest())


def private_file(path, flags):
    return os.open(path, flags, 0o600)


def save_photo(photo, created_files):
    directory = settings.BOOKING_PHOTO_DIR
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / str(uuid4())
    with open(path, "xb", opener=private_file) as output:
        created_files.append(path)
        output.write(photo.content)
    return path.name


def clean_up_photos(paths):
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove rolled-back booking photo %s", path.name)
