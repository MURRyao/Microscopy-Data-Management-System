from dataclasses import dataclass
from pathlib import Path

from extract import calculate_sha256, extract_image


@dataclass(frozen=True)
class PreparedAsset:
    path: Path
    file_format: str
    byte_size: int
    sha256: str


def validate_and_prepare(file_path: str) -> PreparedAsset:
    path = extract_image(file_path)
    return PreparedAsset(
        path=path,
        file_format=path.suffix.lower().lstrip("."),
        byte_size=path.stat().st_size,
        sha256=calculate_sha256(path),
    )
