import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ("car_models.csv", "features.csv", "categories.csv", "compatibility.csv")
SYN = ("users.csv", "user_cars.csv", "preferences.csv", "interactions.csv")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                    encoding="utf8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(raw, manifest, data=None):
    for name in RAW + (SYN if data is not None else ()):
        path = (raw if name in RAW else data) / name
        if digest(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"CSV checksum mismatch: {path}")
