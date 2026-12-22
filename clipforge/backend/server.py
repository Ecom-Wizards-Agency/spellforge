"""ClipForge AI Video Editor — aiohttp REST & media streaming server."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import time
import uuid

from aiohttp import web

from config import (
    ASPECT_RATIOS,
    BASE_DIR,
    BGM_DIR,
    DOCUMENTS_ROOT,
    LIBRARY_CACHE_FILE,
    PROJECTS_DIR,
    SBV_BEAT_TEMPLATES,
    SFX_DIR,
    SUBTITLE_PRESETS,
    TRANSITION_TYPES,
    ensure_directories,
    load_settings,
    save_settings,
)
from engine.asset_indexer import scan_library
from engine.media_probe import extract_waveform_peaks, generate_thumbnail, probe_media
from engine.renderer import render_project
from engine.sample_generator import populate_demo_project
from engine.script_matcher import build_auto_edit_plan, parse_script_beats
from engine.sfx_synth import ensure_starter_audio
from engine.silence_cutter import detect_speech_segments, recompute_timeline_positions
from engine.transcriber import (
    align_script_to_segments,
    export_ass,
    export_sbv,
    export_srt,
    map_words_and_build_captions,
    transcribe_with_whisper,
)

EXECUTOR = ThreadPoolExecutor(max_workers=3)
RENDER_JOBS: dict[str, dict] = {}
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


def _project_file(project_id: str) -> Path:
    return PROJECTS_DIR / project_id / "project.json"


def _load_project(project_id: str) -> dict:
    pfile = _project_file(project_id)
    if not pfile.exists():
        raise web.HTTPNotFound(text=json.dumps({"error": "Project not found"}), content_type="application/json")
    return json.loads(pfile.read_text(encoding="utf-8"))


def _save_project(project: dict) -> dict:
    pid = project["id"]
    pdir = PROJECTS_DIR / pid
    pdir.mkdir(parents=True, exist_ok=True)
    project["updated_at"] = time.time()
    _project_file(pid).write_text(json.dumps(project, indent=2), encoding="utf-8")
    return project


def _new_project_dict(name: str = "Untitled UGC Ad", mode: str = "ugc", aspect_ratio: str = "9:16") -> dict:
    pid = uuid.uuid4().hex[:10]
    return {
        "id": pid,
        "name": name,
        "mode": mode,
        "aspect_ratio": aspect_ratio,
        "created_at": time.time(),
        "updated_at": time.time(),
        "aroll_path": "",
        "aroll_name": "",
        "aroll_thumb": "",
        "aroll_info": {},
        "aroll_waveform": [],
        "script": "",
        "beats": [],
        "silence_settings": {
            "threshold_db": -32,
            "min_silence_duration": 0.35,
            "padding": 0.09,
            "voice_band_filter": True,
        },
        "silences": [],
        "segments": [],
        "edited_duration": 0.0,
        "source_words": [],
        "transcript_text": "",
        "transcript_engine": "",
        "captions": [],
        "subtitle_preset": (
            "minimal_brand" if mode == "sbv"
            else ("explainer_clean" if mode == "explainer_ugc" else ("organic_native" if mode == "organic_ugc" else "hormozi_pop"))
        ),
        "subtitle_style": dict(SUBTITLE_PRESETS[
            "minimal_brand" if mode == "sbv"
            else ("explainer_clean" if mode == "explainer_ugc" else ("organic_native" if mode == "organic_ugc" else "hormozi_pop"))
        ]),
        "burn_subtitles": mode not in ("explainer_ugc", "sbv"),
        "mute_audio": mode == "sbv",
        "uploaded_broll": [],
        "uploaded_sfx": [],
        "uploaded_music": [],
        "broll_track": [],
        "transitions_track": [],
        "overlays_track": [],
        "sfx_track": [],
        "bgm": {
            "enabled": mode not in ("organic_ugc", "sbv"),
            "asset_id": "",
            "name": "",
            "path": "",
            "volume": 0.12 if mode == "explainer_ugc" else (0.10 if mode == "organic_ugc" else (0.22 if mode == "cut_video" else 0.24)),
            "ducking": True,
        },
        "last_render": None,
    }


def _load_library_cached() -> dict:
    if LIBRARY_CACHE_FILE.exists():
        try:
            return json.loads(LIBRARY_CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    settings = load_settings()
    return scan_library(settings["library_folders"], LIBRARY_CACHE_FILE)


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        resp = await handler(request)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization,Range"
    return resp


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "app": "ClipForge AI Video Editor"})


async def get_presets(request: web.Request) -> web.Response:
    return web.json_response({
        "aspect_ratios": ASPECT_RATIOS,
        "subtitle_presets": SUBTITLE_PRESETS,
        "transitions": TRANSITION_TYPES,
        "sbv_beats": SBV_BEAT_TEMPLATES,
    })


async def get_settings(request: web.Request) -> web.Response:
    return web.json_response(load_settings())


async def update_settings(request: web.Request) -> web.Response:
    body = await request.json()
    current = load_settings()
    current.update(body)
    saved = save_settings(current)
    return web.json_response(saved)


async def get_library(request: web.Request) -> web.Response:
    return web.json_response(_load_library_cached())


async def rescan_library(request: web.Request) -> web.Response:
    settings = load_settings()
    loop = asyncio.get_running_loop()
    lib = await loop.run_in_executor(
        EXECUTOR, scan_library, settings["library_folders"], LIBRARY_CACHE_FILE
    )
    return web.json_response(lib)


async def list_projects(request: web.Request) -> web.Response:
    ensure_directories()
    items = []
    for pdir in PROJECTS_DIR.iterdir():
        pfile = pdir / "project.json"
        if pfile.exists():
            try:
                p = json.loads(pfile.read_text(encoding="utf-8"))
                items.append({
                    "id": p["id"],
                    "name": p["name"],
                    "mode": p.get("mode", "ugc"),
                    "aspect_ratio": p.get("aspect_ratio", "9:16"),
                    "edited_duration": p.get("edited_duration", 0.0),
                    "updated_at": p.get("updated_at", 0.0),
                    "has_aroll": bool(p.get("aroll_path")),
                })
            except Exception:
                continue
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return web.json_response({"projects": items})


async def create_project(request: web.Request) -> web.Response:
    body = await request.json() if request.can_read_body else {}
    proj = _new_project_dict(
        name=body.get("name", "Untitled UGC Ad"),
        mode=body.get("mode", "ugc"),
        aspect_ratio=body.get("aspect_ratio", "9:16"),
    )
    _save_project(proj)
    return web.json_response(proj)


async def create_demo_project(request: web.Request) -> web.Response:
    proj = _new_project_dict(name="GlowDrop Serum — SBV Demo Ad", mode="sbv", aspect_ratio="9:16")
    pdir = PROJECTS_DIR / proj["id"]
    pdir.mkdir(parents=True, exist_ok=True)
    loop = asyncio.get_running_loop()
    demo_data = await loop.run_in_executor(EXECUTOR, populate_demo_project, pdir)
    proj.update(demo_data)
    _save_project(proj)
    return web.json_response(proj)


async def get_project(request: web.Request) -> web.Response:
    proj = _load_project(request.match_info["id"])
    return web.json_response(proj)


async def update_project(request: web.Request) -> web.Response:
    proj = _load_project(request.match_info["id"])
    body = await request.json()
    for key in (
        "name", "mode", "aspect_ratio", "script", "beats", "silence_settings",
        "segments", "captions", "subtitle_preset", "subtitle_style",
        "burn_subtitles", "mute_audio", "color_profile", "brand_style", "broll_track", "transitions_track", "overlays_track", "sfx_track", "bgm",
    ):
        if key in body:
            proj[key] = body[key]

    if "segments" in body:
        updated_segs, edited_dur = recompute_timeline_positions(proj["segments"])
        proj["segments"] = updated_segs
        proj["edited_duration"] = edited_dur
        if proj.get("source_words"):
            max_w = int((proj.get("subtitle_style") or {}).get("max_words", 3))
            proj["captions"] = map_words_and_build_captions(
                proj["source_words"], updated_segs, max_words_per_cue=max_w
            )

    if "script" in body and "beats" not in body:
        proj["beats"] = parse_script_beats(proj["script"], mode=proj.get("mode", "sbv"))

    _save_project(proj)
    return web.json_response(proj)


async def delete_project(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    pdir = PROJECTS_DIR / pid
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    return web.json_response({"deleted": pid})


async def upload_media(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    proj = _load_project(pid)
    role = request.query.get("role", "broll")
    if role not in ("aroll", "broll", "sfx", "music"):
        role = "broll"

    reader = await request.multipart()
    pdir = PROJECTS_DIR / pid / "media" / role
    thumbs_dir = PROJECTS_DIR / pid / "media" / "thumbs"
    pdir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    saved_items = []
    loop = asyncio.get_running_loop()

    while True:
        part = await reader.next()
        if part is None:
            break
        filename = Path(part.filename or f"upload_{uuid.uuid4().hex[:6]}.mp4").name
        dest = pdir / filename
        with dest.open("wb") as f:
            while True:
                chunk = await part.read_chunk(1024 * 512)
                if not chunk:
                    break
                f.write(chunk)

        info = await loop.run_in_executor(EXECUTOR, probe_media, dest)
        item_id = uuid.uuid4().hex[:10]

        if role == "aroll":
            waveform = await loop.run_in_executor(EXECUTOR, extract_waveform_peaks, dest, 160)
            thumb = thumbs_dir / f"aroll_{item_id}.jpg"
            await loop.run_in_executor(EXECUTOR, generate_thumbnail, dest, thumb, 0.4)
            proj["aroll_path"] = str(dest.resolve())
            proj["aroll_name"] = filename
            proj["aroll_info"] = info
            proj["aroll_waveform"] = waveform
            proj["aroll_thumb"] = str(thumb.resolve()) if thumb.exists() else ""
            # Initialize single full segment before silence cut
            dur = info.get("duration", 0.0)
            proj["segments"] = [{
                "id": "seg-1",
                "source_start": 0.0,
                "source_end": dur,
                "timeline_start": 0.0,
                "timeline_end": dur,
                "duration": dur,
                "enabled": True,
            }]
            proj["edited_duration"] = dur
            saved_items.append({"role": "aroll", "name": filename, "info": info})
        else:
            thumb_str = ""
            if role == "broll":
                thumb = thumbs_dir / f"broll_{item_id}.jpg"
                await loop.run_in_executor(EXECUTOR, generate_thumbnail, dest, thumb, 0.3)
                if thumb.exists():
                    thumb_str = str(thumb.resolve())
            tags = [t.lower() for t in Path(filename).stem.replace("-", "_").split("_") if len(t) >= 2]
            entry = {
                "id": f"{role}-{item_id}",
                "category": role,
                "name": filename,
                "path": str(dest.resolve()),
                "thumb": thumb_str,
                "tags": tags,
                "duration": info.get("duration", 0.0),
                "width": info.get("width", 0),
                "height": info.get("height", 0),
            }
            bucket = "uploaded_broll" if role == "broll" else ("uploaded_sfx" if role == "sfx" else "uploaded_music")
            proj[bucket].append(entry)
            saved_items.append(entry)

    _save_project(proj)
    return web.json_response({"uploaded": saved_items, "project": proj})


def _run_silence_analysis(proj: dict, params: dict) -> dict:
    if not proj.get("aroll_path"):
        raise ValueError("Upload an A-roll video first.")
    s_cfg = dict(proj.get("silence_settings") or {})
    s_cfg.update(params)
    proj["silence_settings"] = s_cfg

    res = detect_speech_segments(
        proj["aroll_path"],
        threshold_db=float(s_cfg.get("threshold_db", -32.0)),
        min_silence_duration=float(s_cfg.get("min_silence_duration", 0.35)),
        padding=float(s_cfg.get("padding", 0.09)),
        voice_band_filter=bool(s_cfg.get("voice_band_filter", True)),
    )
    proj["silences"] = res["silences"]
    proj["segments"] = res["segments"]
    proj["edited_duration"] = res["edited_duration"]

    if proj.get("source_words"):
        max_w = int((proj.get("subtitle_style") or {}).get("max_words", 3))
        proj["captions"] = map_words_and_build_captions(
            proj["source_words"], proj["segments"], max_words_per_cue=max_w
        )
    return proj


def _run_transcription(proj: dict, settings: dict) -> dict:
    if not proj.get("aroll_path"):
        raise ValueError("Upload an A-roll video first.")
    if not proj.get("segments"):
        _run_silence_analysis(proj, {})

    model_size = settings.get("whisper_model", "base")
    tr = transcribe_with_whisper(proj["aroll_path"], model_size=model_size)
    words = tr.get("words") or []
    engine_label = tr.get("engine", "unknown")

    if not words and proj.get("script", "").strip():
        words = align_script_to_segments(proj["script"], proj["segments"])
        engine_label = "script-forced-alignment"

    proj["source_words"] = words
    proj["transcript_text"] = tr.get("text") or " ".join(w["word"] for w in words)
    proj["transcript_engine"] = engine_label

    max_w = int((proj.get("subtitle_style") or {}).get("max_words", 3))
    proj["captions"] = map_words_and_build_captions(words, proj["segments"], max_words_per_cue=max_w)
    return proj


async def analyze_silence_endpoint(request: web.Request) -> web.Response:
    proj = _load_project(request.match_info["id"])
    body = await request.json() if request.can_read_body else {}
    loop = asyncio.get_running_loop()
    try:
        proj = await loop.run_in_executor(EXECUTOR, _run_silence_analysis, proj, body)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    _save_project(proj)
    return web.json_response(proj)


async def transcribe_endpoint(request: web.Request) -> web.Response:
    proj = _load_project(request.match_info["id"])
    settings = load_settings()
    loop = asyncio.get_running_loop()
    try:
        proj = await loop.run_in_executor(EXECUTOR, _run_transcription, proj, settings)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    _save_project(proj)
    return web.json_response(proj)


async def auto_edit_endpoint(request: web.Request) -> web.Response:
    """One-click AI pipeline: silence cut -> Whisper captions -> script B-roll, transitions, SFX & BGM."""
    proj = _load_project(request.match_info["id"])
    body = await request.json() if request.can_read_body else {}
    if "script" in body:
        proj["script"] = body["script"]
    if "mode" in body:
        proj["mode"] = body["mode"]

    settings = load_settings()
    library = _load_library_cached()
    loop = asyncio.get_running_loop()

    def _pipeline():
        _run_silence_analysis(proj, body.get("silence_settings", {}))
        _run_transcription(proj, settings)
        plan = build_auto_edit_plan(proj, library, settings)
        proj.update(plan)
        return proj

    try:
        proj = await loop.run_in_executor(EXECUTOR, _pipeline)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)

    _save_project(proj)
    return web.json_response(proj)


async def start_render_endpoint(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    proj = _load_project(pid)
    out_mp4 = PROJECTS_DIR / pid / "exports" / f"{pid}_export.mp4"

    RENDER_JOBS[pid] = {"status": "running", "progress": 5, "message": "Queued render...", "error": None}
    loop = asyncio.get_running_loop()

    def _job():
        def cb(pct: int, msg: str):
            RENDER_JOBS[pid]["progress"] = pct
            RENDER_JOBS[pid]["message"] = msg

        try:
            res = render_project(proj, out_mp4, progress_cb=cb)
            proj["last_render"] = res
            _save_project(proj)
            RENDER_JOBS[pid].update({"status": "done", "progress": 100, "message": "Render complete!", "result": res})
        except Exception as exc:
            RENDER_JOBS[pid].update({"status": "error", "message": "Render failed", "error": str(exc)})

    loop.run_in_executor(EXECUTOR, _job)
    return web.json_response(RENDER_JOBS[pid])


async def render_status_endpoint(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    job = RENDER_JOBS.get(pid)
    if not job:
        proj = _load_project(pid)
        if proj.get("last_render") and Path(proj["last_render"]["output_path"]).exists():
            return web.json_response({"status": "done", "progress": 100, "message": "Ready", "result": proj["last_render"]})
        return web.json_response({"status": "idle", "progress": 0, "message": ""})
    return web.json_response(job)


async def download_render_endpoint(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    proj = _load_project(pid)
    lr = proj.get("last_render") or {}
    out_path = Path(lr.get("output_path") or (PROJECTS_DIR / pid / "exports" / f"{pid}_export.mp4"))
    if not out_path.exists():
        raise web.HTTPNotFound(text="Rendered video not found")
    safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in proj.get("name", "export")).strip() or "export"
    return web.FileResponse(
        out_path,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.mp4"'},
    )


async def export_subtitles_endpoint(request: web.Request) -> web.Response:
    pid = request.match_info["id"]
    proj = _load_project(pid)
    fmt = request.query.get("format", "srt").lower()
    captions = proj.get("captions", [])

    if fmt == "sbv":
        content = export_sbv(captions)
        ext = "sbv"
    elif fmt == "ass":
        ar = ASPECT_RATIOS.get(proj.get("aspect_ratio", "9:16"), ASPECT_RATIOS["9:16"])
        preset_id = proj.get("subtitle_preset", "hormozi_pop")
        style = dict(SUBTITLE_PRESETS.get(preset_id, SUBTITLE_PRESETS["hormozi_pop"]))
        if proj.get("subtitle_style"):
            style.update(proj["subtitle_style"])
        content = export_ass(captions, style, ar["width"], ar["height"])
        ext = "ass"
    else:
        content = export_srt(captions)
        ext = "srt"

    return web.Response(
        text=content,
        content_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{pid}_captions.{ext}"'},
    )


async def serve_media(request: web.Request) -> web.Response:
    raw_path = request.query.get("path", "")
    if not raw_path:
        raise web.HTTPBadRequest(text="Missing path")
    target = Path(raw_path).resolve()
    if not target.exists() or not target.is_file():
        raise web.HTTPNotFound(text="Media file not found")

    # Allow files inside backend dir, user's Documents, or configured library folders
    settings = load_settings()
    allowed_roots = [BASE_DIR.resolve(), DOCUMENTS_ROOT.resolve()]
    for cat_folders in settings.get("library_folders", {}).values():
        for f in cat_folders:
            try:
                allowed_roots.append(Path(f).resolve())
            except Exception:
                pass

    is_allowed = any(target == root or root in target.parents for root in allowed_roots)
    if not is_allowed:
        raise web.HTTPForbidden(text="Access denied")
    return web.FileResponse(target)


async def serve_spa(request: web.Request) -> web.Response:
    if not FRONTEND_DIST.exists():
        return web.Response(
            text="ClipForge AI Backend Running. Build frontend (`npm run build`) or run Vite dev server.",
            content_type="text/plain",
        )
    rel = request.match_info.get("tail", "")
    candidate = (FRONTEND_DIST / rel).resolve() if rel else FRONTEND_DIST / "index.html"
    if candidate.exists() and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
        return web.FileResponse(candidate)
    return web.FileResponse(FRONTEND_DIST / "index.html")


def create_app() -> web.Application:
    ensure_directories()
    ensure_starter_audio(SFX_DIR, BGM_DIR)

    app = web.Application(middlewares=[cors_middleware], client_max_size=1024 * 1024 * 1024)
    app.router.add_get("/api/health", health)
    app.router.add_get("/api/presets", get_presets)
    app.router.add_get("/api/settings", get_settings)
    app.router.add_put("/api/settings", update_settings)
    app.router.add_get("/api/library", get_library)
    app.router.add_post("/api/library/rescan", rescan_library)

    app.router.add_get("/api/projects", list_projects)
    app.router.add_post("/api/projects", create_project)
    app.router.add_post("/api/projects/demo", create_demo_project)
    app.router.add_get("/api/projects/{id}", get_project)
    app.router.add_put("/api/projects/{id}", update_project)
    app.router.add_delete("/api/projects/{id}", delete_project)

    app.router.add_post("/api/projects/{id}/upload", upload_media)
    app.router.add_post("/api/projects/{id}/analyze-silence", analyze_silence_endpoint)
    app.router.add_post("/api/projects/{id}/transcribe", transcribe_endpoint)
    app.router.add_post("/api/projects/{id}/auto-edit", auto_edit_endpoint)
    app.router.add_post("/api/projects/{id}/render", start_render_endpoint)
    app.router.add_get("/api/projects/{id}/render-status", render_status_endpoint)
    app.router.add_get("/api/projects/{id}/download-render", download_render_endpoint)
    app.router.add_get("/api/projects/{id}/export-subtitles", export_subtitles_endpoint)
    app.router.add_get("/api/media", serve_media)

    app.router.add_get("/", serve_spa)
    app.router.add_get("/{tail:.*}", serve_spa)
    return app


def _pick_free_port(preferred: int = 8910) -> int:
    import socket
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


if __name__ == "__main__":
    import os
    port = int(os.environ.get("CLIPFORGE_PORT", _pick_free_port(8910)))
    print(f"ClipForge AI running at http://127.0.0.1:{port}", flush=True)
    web.run_app(create_app(), host="127.0.0.1", port=port)
