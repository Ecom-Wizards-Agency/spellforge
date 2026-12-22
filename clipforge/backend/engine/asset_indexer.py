"""Local media asset indexer for B-roll, SFX, and background music libraries."""

from pathlib import Path
import hashlib
import json
import re
from .media_probe import probe_media

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"}


def _tokenize_tags(path: Path, root: Path) -> list[str]:
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    raw = " ".join(rel.parts)
    stem_clean = re.sub(r"\.[^.]+$", "", raw)
    tokens = re.split(r"[^a-zA-Z0-9]+", stem_clean.lower())
    stop = {"the", "and", "for", "with", "clip", "video", "audio", "sfx", "bgm", "music", "wav", "mp4", "mov", "mp3"}
    seen = []
    for tok in tokens:
        if len(tok) >= 2 and tok not in stop and tok not in seen:
            seen.append(tok)
    return seen


def _asset_id(path: Path) -> str:
    return hashlib.sha1(str(path).lower().encode("utf-8")).hexdigest()[:12]


def scan_library(library_folders: dict, cache_file: Path, quick_probe_limit: int = 120) -> dict:
    """Scan configured local folders and return indexed broll, sfx, and music items."""
    existing_by_path: dict[str, dict] = {}
    if cache_file.exists():
        try:
            old = json.loads(cache_file.read_text(encoding="utf-8"))
            for cat in ("broll", "sfx", "music"):
                for item in old.get(cat, []):
                    existing_by_path[item["path"]] = item
        except Exception:
            pass

    result = {"broll": [], "sfx": [], "music": []}
    probed_count = 0

    for category in ("broll", "sfx", "music"):
        exts = (VIDEO_EXTS | IMAGE_EXTS) if category == "broll" else AUDIO_EXTS
        seen_paths: set[str] = set()
        for folder_str in library_folders.get(category, []):
            folder = Path(folder_str)
            if not folder.exists() or not folder.is_dir():
                continue
            for file_path in folder.rglob("*"):
                if not file_path.is_file() or file_path.suffix.lower() not in exts:
                    continue
                abs_str = str(file_path.resolve())
                if abs_str in seen_paths:
                    continue
                seen_paths.add(abs_str)

                mtime = file_path.stat().st_mtime
                cached = existing_by_path.get(abs_str)
                if cached and cached.get("mtime") == mtime:
                    result[category].append(cached)
                    continue

                is_img = file_path.suffix.lower() in IMAGE_EXTS
                if is_img:
                    meta = {"duration": 4.0, "width": 1080, "height": 1920, "has_audio": False}
                elif probed_count < quick_probe_limit:
                    meta = probe_media(file_path)
                    probed_count += 1
                else:
                    meta = {"duration": 5.0 if category == "broll" else 1.0, "width": 1080, "height": 1920, "has_audio": True}

                item = {
                    "id": _asset_id(file_path),
                    "category": category,
                    "media_type": "image" if is_img else ("video" if category == "broll" else "audio"),
                    "name": file_path.name,
                    "path": abs_str,
                    "folder": str(folder),
                    "tags": _tokenize_tags(file_path, folder),
                    "duration": meta.get("duration", 0.0),
                    "width": meta.get("width", 0),
                    "height": meta.get("height", 0),
                    "mtime": mtime,
                }
                result[category].append(item)

    cache_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
