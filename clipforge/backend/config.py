"""Configuration, presets, and storage paths for ClipForge AI Video Editor."""

from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
SFX_DIR = ASSETS_DIR / "sfx"
BGM_DIR = ASSETS_DIR / "bgm"
PROJECTS_DIR = BASE_DIR / "projects"
SETTINGS_FILE = BASE_DIR / "settings.json"
LIBRARY_CACHE_FILE = BASE_DIR / "library_index.json"

DOCUMENTS_ROOT = Path.home() / "Documents"

DEFAULT_LIBRARY_FOLDERS = {
    "broll": [],
    "sfx": [
        str(SFX_DIR),
        str(DOCUMENTS_ROOT / "SoundsCrate"),
        str(DOCUMENTS_ROOT / "Production Crate" / "SoundsCrate"),
    ],
    "music": [
        str(BGM_DIR),
        str(DOCUMENTS_ROOT / "Epidemic Sound"),
        str(DOCUMENTS_ROOT / "mubert"),
    ],
}

ASPECT_RATIOS = {
    "9:16": {"width": 1080, "height": 1920, "label": "9:16 Vertical (TikTok / Reels / Shorts)"},
    "4:5": {"width": 1080, "height": 1350, "label": "4:5 Feed (Meta / IG Ads)"},
    "1:1": {"width": 1080, "height": 1080, "label": "1:1 Square"},
    "16:9": {"width": 1920, "height": 1080, "label": "16:9 Landscape (YouTube / Amazon SBV)"},
}

SUBTITLE_PRESETS = {
    "hormozi_pop": {
        "name": "Hormozi Bold Pop",
        "font": "Arial Black",
        "font_size": 74,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FFE600",
        "outline_color": "#000000",
        "bg_color": "#000000",
        "bg_opacity": 0.0,
        "outline_width": 6,
        "shadow": 3,
        "uppercase": True,
        "position": "bottom_center",
        "margin_v": 280,
        "max_words": 3,
        "bold": True,
    },
    "tiktok_pill": {
        "name": "TikTok Clean Pill",
        "font": "Arial",
        "font_size": 58,
        "primary_color": "#FFFFFF",
        "highlight_color": "#00F5D4",
        "outline_color": "#111111",
        "bg_color": "#0F172A",
        "bg_opacity": 0.78,
        "outline_width": 2,
        "shadow": 0,
        "uppercase": False,
        "position": "bottom_center",
        "margin_v": 250,
        "max_words": 4,
        "bold": True,
    },
    "ugc_neon": {
        "name": "UGC Neon Hook",
        "font": "Impact",
        "font_size": 72,
        "primary_color": "#F8FAFC",
        "highlight_color": "#FF3B8B",
        "outline_color": "#0B0F19",
        "bg_color": "#000000",
        "bg_opacity": 0.0,
        "outline_width": 5,
        "shadow": 4,
        "uppercase": True,
        "position": "center_lower",
        "margin_v": 420,
        "max_words": 3,
        "bold": True,
    },
    "minimal_brand": {
        "name": "Minimal Brand Serif",
        "font": "Georgia",
        "font_size": 54,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FCD34D",
        "outline_color": "#1E293B",
        "bg_color": "#000000",
        "bg_opacity": 0.45,
        "outline_width": 2,
        "shadow": 2,
        "uppercase": False,
        "position": "bottom_center",
        "margin_v": 220,
        "max_words": 5,
        "bold": False,
    },
    "organic_native": {
        "name": "Organic Native UGC",
        "font": "Arial",
        "font_size": 54,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FFFFFF",
        "outline_color": "#000000",
        "bg_color": "#000000",
        "bg_opacity": 0.0,
        "outline_width": 4,
        "shadow": 1,
        "uppercase": False,
        "position": "bottom_center",
        "margin_v": 560,
        "max_words": 3,
        "bold": True,
        "highlight_active_word": False,
    },
    "explainer_clean": {
        "name": "Explainer Clean Editorial",
        "font": "Arial",
        "font_size": 46,
        "primary_color": "#FFFFFF",
        "highlight_color": "#F4DF95",
        "outline_color": "#111111",
        "bg_color": "#000000",
        "bg_opacity": 0.0,
        "outline_width": 3,
        "shadow": 2,
        "uppercase": False,
        "position": "bottom_center",
        "margin_v": 150,
        "max_words": 4,
        "bold": True,
        "highlight_active_word": False,
    },
}

TRANSITION_TYPES = [
    {"id": "cut", "label": "Hard Jump Cut"},
    {"id": "slideleft", "label": "Whip Slide Left"},
    {"id": "slideright", "label": "Whip Slide Right"},
    {"id": "wipeleft", "label": "Fast Wipe"},
    {"id": "fade", "label": "Smooth Dissolve"},
    {"id": "fadeblack", "label": "Luxury Dip to Dark"},
    {"id": "fadewhite", "label": "Clean Flash Cut"},
    {"id": "zoomin", "label": "Punch Zoom"},
]

BRAND_TRANSITION_PROFILES = {
    "luxury": {
        "label": "Luxury / Editorial (Fine Supplements, Skincare, Watches, Fragrance)",
        "primary_transition": "fade",
        "secondary_transition": "fadeblack",
        "xfade_name": "fade",
        "transition_duration": 0.42,
        "text_animate": "sbv_fade",
        "accent": "#E0C280",
        "keywords": [
            "luxury", "gold", "navy", "corbel", "blissta", "nattokinase", "premium",
            "watch", "fragrance", "perfume", "silk", "elixir", "jewelry", "cinema", "prestige",
        ],
    },
    "clinical": {
        "label": "Clinical / Clean Beauty (Dermatology, Skincare, Oral Care, Minimalist)",
        "primary_transition": "wipeleft",
        "secondary_transition": "fadewhite",
        "xfade_name": "smoothleft",
        "transition_duration": 0.30,
        "text_animate": "fade",
        "accent": "#38BDF8",
        "keywords": [
            "clinical", "dermatologist", "derma", "clean", "hyaluronic", "retinol",
            "peptide", "serum", "dental", "medical", "pure", "minimal", "hydrate", "spf", "lab",
        ],
    },
    "organic": {
        "label": "Organic / Botanical (Wellness, Herbal, Natural Food, Linen & Home)",
        "primary_transition": "fade",
        "secondary_transition": "slideright",
        "xfade_name": "dissolve",
        "transition_duration": 0.35,
        "text_animate": "sbv_fade",
        "accent": "#C87E84",
        "keywords": [
            "organic", "botanical", "natural", "leaf", "herbal", "linen", "bed",
            "clay", "olive", "sage", "tea", "matcha", "plant", "tonuvia", "mulberry", "earth",
        ],
    },
    "tech": {
        "label": "Tech / Precision Gear (Electronics, Gadgets, Smart Home, Auto Tools)",
        "primary_transition": "slideleft",
        "secondary_transition": "wipeleft",
        "xfade_name": "wiperight",
        "transition_duration": 0.22,
        "text_animate": "slide_up",
        "accent": "#3B82F6",
        "keywords": [
            "tech", "smart", "pro", "usb", "wireless", "bluetooth", "charger",
            "scanner", "obd", "gadget", "camera", "led", "drone", "laptop", "device", "app",
        ],
    },
    "bold": {
        "label": "Bold / High-Energy DTC (Fitness, Sports, Energy, Snacks, Performance)",
        "primary_transition": "slideleft",
        "secondary_transition": "fadewhite",
        "xfade_name": "slideleft",
        "transition_duration": 0.18,
        "text_animate": "slide_up",
        "accent": "#EF4444",
        "keywords": [
            "energy", "protein", "workout", "fitness", "gym", "sport", "athletic",
            "preworkout", "bold", "extreme", "snack", "spicy", "crunch", "fast", "boost", "power",
        ],
    },
}

SBV_BEAT_TEMPLATES = [
    {"type": "HOOK", "label": "Hook (0-3s)", "hint": "Scroll-stopping problem/claim or visual surprise"},
    {"type": "PROBLEM", "label": "Problem / Agitate", "hint": "Show the pain point your customer feels"},
    {"type": "DEMO", "label": "Solution & Product Demo", "hint": "Show product in action, texture, UI, or unboxing"},
    {"type": "PROOF", "label": "Social Proof / Results", "hint": "Before/after, reviews, stats, or creator reaction"},
    {"type": "CTA", "label": "Call To Action", "hint": "Offer, urgency, and clear next step (link/cart)"},
]


def ensure_directories() -> None:
    """Create required backend directories if missing."""
    for folder in (ASSETS_DIR, SFX_DIR, BGM_DIR, PROJECTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def load_settings() -> dict:
    """Load persisted editor settings or initialize defaults."""
    ensure_directories()
    defaults = {
        "library_folders": DEFAULT_LIBRARY_FOLDERS,
        "whisper_model": "base",
        "silence_threshold_db": -32,
        "min_silence_duration": 0.35,
        "speech_padding": 0.09,
        "voice_band_filter": True,
        "ai_provider": "local",
        "gemini_api_key": "",
        "openai_api_key": "",
        "pexels_api_key": "",
    }
    if not SETTINGS_FILE.exists():
        save_settings(defaults)
        return defaults
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        for k, v in defaults.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return defaults


def save_settings(settings: dict) -> dict:
    """Persist settings to disk."""
    ensure_directories()
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    return settings
