from hashlib import sha256
from pathlib import Path

ALLOWED_SUFFIXES = {".nd2", ".tif", ".tiff"}


def extract_image(file_path: str) -> Path:
    """Validate a local raw microscopy file without decoding or converting it."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError("Указанный файл не найден.")
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("Поддерживаются только файлы ND2, TIF и TIFF.")
    if path.stat().st_size == 0:
        raise ValueError("Нельзя загрузить пустой файл.")
    return path


def calculate_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()
