"""UGC & SBV script-directed editor: parses script beats + inline edit directions, aligns to transcript, and builds B-roll, transition, SFX & BGM tracks."""

from difflib import SequenceMatcher
import json
import re
import requests

from config import BRAND_TRANSITION_PROFILES

ECOM_SYNONYMS = {
    "hook": {"hook", "attention", "stop", "scroll", "secret", "wait", "shock", "problem", "intro"},
    "problem": {"problem", "pain", "tired", "hate", "annoying", "broken", "mess", "dry", "acne", "slow", "before"},
    "demo": {"demo", "product", "apply", "pour", "use", "unbox", "unboxing", "texture", "closeup", "how", "feature", "app", "screen"},
    "proof": {"proof", "result", "results", "after", "glow", "review", "reviews", "rating", "stars", "happy", "customer", "testimonial"},
    "cta": {"cta", "buy", "shop", "link", "cart", "discount", "sale", "offer", "today", "now", "order", "bundle"},
}

BEAT_DEFAULT_TRANSITION = {
    "HOOK": "zoomin",
    "PROBLEM": "slideleft",
    "DEMO": "wipeleft",
    "PROOF": "fade",
    "CTA": "fadewhite",
}

VALID_TRANSITIONS = {"cut", "slideleft", "slideright", "wipeleft", "fade", "fadeblack", "fadewhite", "zoomin"}


def infer_brand_style(text: str, project_name: str = "", mode: str = "sbv") -> str:
    """Infer product brand archetype (luxury, clinical, organic, tech, bold) from script/brief/filename."""
    corpus = f"{project_name} {text}".lower()
    tokens = set(re.findall(r"[a-z0-9]+", corpus))
    best_style = "luxury" if mode == "sbv" else ("organic" if mode in ("organic_ugc", "explainer_ugc") else "bold")
    best_score = 0
    for style_key, prof in BRAND_TRANSITION_PROFILES.items():
        score = sum(2 if kw in tokens else (1 if kw in corpus else 0) for kw in prof["keywords"])
        if score > best_score:
            best_score = score
            best_style = style_key
    return best_style

_DIRECTIVE_RE = re.compile(r"\[([^\]]+)\]")
_BEAT_TAG_RE = re.compile(r"^(HOOK|PROBLEM|AGITATE|SOLUTION|DEMO|PROOF|SOCIAL\s*PROOF|CTA)\b", re.I)


def _normalize_transition(raw: str) -> str:
    val = raw.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
    aliases = {
        "whipleft": "slideleft",
        "whipslideleft": "slideleft",
        "whipright": "slideright",
        "whipslideright": "slideright",
        "wipe": "wipeleft",
        "dissolve": "fade",
        "crossfade": "fade",
        "dip": "fadeblack",
        "dipblack": "fadeblack",
        "fadeblack": "fadeblack",
        "flash": "fadewhite",
        "flashcut": "fadewhite",
        "zoom": "zoomin",
        "punchzoom": "zoomin",
        "jump": "cut",
        "jumpcut": "cut",
    }
    val = aliases.get(val, val)
    return val if val in VALID_TRANSITIONS else "slideleft"


def _parse_formula_tokens(expr: str) -> list[dict]:
    """Parse '[FORMULA: pink_clay:Pink Clay = hazelnut:Hazelnut]' or 'Oatmeal = Sage + Olive' into tokens."""
    parts = re.split(r"\s*(=|\+|->|→|×)\s*", expr.strip())
    tokens: list[dict] = []
    for raw in parts:
        p = raw.strip()
        if not p:
            continue
        if p in ("=", "+", "->", "→", "×"):
            tokens.append({"kind": "op", "text": "→" if p == "->" else p})
            continue
        color = ""
        text = p
        if ":" in p:
            c_part, t_part = p.split(":", 1)
            color = c_part.strip()
            text = t_part.strip()
        else:
            color = p.lower().replace(" ", "_").replace("è", "e").replace("é", "e")
        tokens.append({"kind": "swatch", "text": text, "color": color})
    return tokens


def _parse_pill_item(token: str, default_color: str = "black") -> dict:
    """Parse 'white:SHOP 1' or 'red-lg:$2,400' or plain 'O2 SENSOR' into a pill item dict."""
    t = token.strip()
    color = default_color
    size = "md"
    if ":" in t:
        prefix, rest = t.split(":", 1)
        p_low = prefix.strip().lower()
        parts = p_low.split("-")
        if parts[0] in ("white", "black", "red", "green", "yellow"):
            color = parts[0]
            if len(parts) > 1 and parts[1] in ("sm", "md", "lg"):
                size = parts[1]
            t = rest.strip()
    return {"text": t, "color": color, "size": size}


def parse_script_beats(script_text: str, mode: str = "sbv") -> list[dict]:
    """Parse an e-com script into structured beats with inline edit directions.

    Supports directives inside [...] on any line, e.g.:
      [HOOK] [SFX: riser] Stop scrolling! [BROLL: dry_skin | pip | slideleft]
      [DEMO] Watch this serum [BROLL: serum closeup] [TRANSITION: wipeleft] [SFX: whoosh]
      [AROLL] Keep creator on camera
      [BGM: upbeat]
      [HUD: glasses_rec]
      [HOOK_CARD: Line 1 / Line 2 | sub: Watch how this one reacts]
      [CARD: white:SHOP 1 | black:CATALYTIC CONVERTER | red-lg:$2,400 | progressive]
      [CHECK: WHAT THE CODE MEANS | WHAT IT SHOULD COST | progressive]
      [SCOREBOARD: SHOP 1 | $2,400 | x ; SHOP 2 | $1,800 | x ; SHOP 3 | $480 | check]
      [STICKER: red:Link below | pos: lower]
      [HIGHLIGHT: 0.22, 0.56, 0.56, 0.06]
    """
    lines = [ln.strip() for ln in script_text.splitlines() if ln.strip()]
    if not lines:
        return []

    beats: list[dict] = []
    global_bgm_query = ""
    global_hud = ""
    global_brand_style = ""

    for idx, raw_ln in enumerate(lines):
        btype = ""
        directives: dict = {
            "broll_query": "",
            "sfx_query": "",
            "transition": "",
            "layout": "",
            "talking_head_pos": "bottom_right",
            "talking_head_scale": 0.44,
            "talking_head_source": "",
            "zoom_style": "",       # "", "punch_in", "push_in", or "off"
            "zoom_scale": 1.14,
            "force_aroll": False,
            "bgm_query": "",
            "hud": "",
            "overlays": [],
        }

        for tag_body in _DIRECTIVE_RE.findall(raw_ln):
            body = tag_body.strip()
            m_beat = _BEAT_TAG_RE.match(body)
            if m_beat and ":" not in body:
                raw_type = m_beat.group(1).upper()
                if "PROOF" in raw_type:
                    btype = "PROOF"
                elif raw_type in ("SOLUTION", "DEMO"):
                    btype = "DEMO"
                elif raw_type == "AGITATE":
                    btype = "PROBLEM"
                else:
                    btype = raw_type
                continue

            upper_b = body.upper()
            if upper_b in ("AROLL", "A-ROLL", "NO_BROLL", "FACE"):
                directives["force_aroll"] = True
            elif upper_b in ("TALKING_HEAD", "TALKINGHEAD", "COMMENTARY", "GREENSCREEN", "GREEN_SCREEN"):
                directives["layout"] = "talking_head"
            elif upper_b in ("ZOOM", "ZOOMIN", "ZOOM_IN", "PUNCH", "PUNCHIN", "PUNCH_IN", "EMPHASIS"):
                directives["zoom_style"] = "punch_in"
            elif upper_b in ("PUSH", "PUSHIN", "PUSH_IN", "SLOW_ZOOM", "SLOWZOOM"):
                directives["zoom_style"] = "push_in"
            elif upper_b in ("NO_ZOOM", "NOZOOM"):
                directives["zoom_style"] = "off"
            elif upper_b in ("NO_HOOK_CARD", "NOHOOKCARD", "NO_HOOK"):
                directives["no_hook_card"] = True
            elif ":" in body:
                key, val = body.split(":", 1)
                key_u = key.strip().upper().replace("-", "").replace("_", "").replace(" ", "")
                val_s = val.strip()
                if key_u == "BROLL":
                    # Allow pipe modifiers: [BROLL: serum | pip | slideleft] or [BROLL: gut_diagram | talking_head | bottom_right]
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    if parts:
                        directives["broll_query"] = parts[0]
                    for mod in parts[1:]:
                        ml = mod.lower().replace("-", "_").replace(" ", "_")
                        if ml in ("talking_head", "talkinghead", "commentary", "green_screen", "greenscreen", "cutout"):
                            directives["layout"] = "talking_head"
                        elif ml in ("bottom_right", "bottom_left", "bottom_center"):
                            directives["talking_head_pos"] = ml
                        elif ml.startswith("pos:"):
                            p_val = ml.split(":", 1)[1].strip()
                            if p_val in ("bottom_right", "bottom_left", "bottom_center"):
                                directives["talking_head_pos"] = p_val
                        elif ml.startswith("scale:"):
                            try:
                                directives["talking_head_scale"] = max(0.24, min(0.58, float(ml.split(":", 1)[1].strip())))
                            except ValueError:
                                pass
                        elif ml in ("split_top", "split_screen", "split", "top_bottom", "splitscreen"):
                            directives["layout"] = "split_top"
                        elif ml in ("pip", "pip_top", "overlay"):
                            directives["layout"] = "pip_top"
                        elif ml in ("pip_bottom", "card_center", "card_left", "card_right"):
                            directives["layout"] = ml
                        elif ml in ("card", "floating"):
                            directives["layout"] = "card_center"
                        elif ml in ("full", "cutaway"):
                            directives["layout"] = "full"
                        else:
                            directives["transition"] = _normalize_transition(ml)
                elif key_u in ("TALKINGHEAD", "COMMENTARY", "GREENSCREEN", "CUTOUT"):
                    # Scene-based background-removed creator commentary over full-screen explanatory B-roll/diagram:
                    # [TALKING_HEAD: gut_diagram.jpg | pos: bottom_right | scale: 0.44 | cut]
                    directives["layout"] = "talking_head"
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    for idx_p, part in enumerate(parts):
                        pl = part.lower().replace("-", "_")
                        if pl.startswith("pos:"):
                            p_val = pl.split(":", 1)[1].strip().replace(" ", "_")
                            if p_val in ("bottom_right", "bottom_left", "bottom_center"):
                                directives["talking_head_pos"] = p_val
                        elif pl.startswith("scale:"):
                            try:
                                directives["talking_head_scale"] = max(0.24, min(0.58, float(pl.split(":", 1)[1].strip())))
                            except ValueError:
                                pass
                        elif pl.startswith(("creator:", "source:", "clip:")):
                            directives["talking_head_source"] = part.split(":", 1)[1].strip()
                        elif pl.replace(" ", "_") in ("bottom_right", "bottom_left", "bottom_center"):
                            directives["talking_head_pos"] = pl.replace(" ", "_")
                        elif pl in VALID_TRANSITIONS:
                            directives["transition"] = _normalize_transition(pl)
                        elif idx_p == 0 and not directives["broll_query"]:
                            directives["broll_query"] = part
                elif key_u in ("SPLIT", "SPLITSCREEN", "SPLITTOP"):
                    # UGC Split-Screen B-roll: TOP half = Product/B-Roll, BOTTOM half = Creator Talking Head
                    # [SPLIT: product_demo.mp4 | cut]
                    directives["layout"] = "split_top"
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    if parts and not directives["broll_query"]:
                        directives["broll_query"] = parts[0]
                    for mod in parts[1:]:
                        ml = mod.lower().replace("-", "_").replace(" ", "_")
                        if ml in VALID_TRANSITIONS:
                            directives["transition"] = _normalize_transition(ml)
                elif key_u in ("ZOOM", "ZOOMIN", "EMPHASIS", "PUNCHIN", "PUSHIN"):
                    # [ZOOM: punch | 1.14] or [ZOOM: push | 1.12] or [ZOOM: off]
                    directives["zoom_style"] = "push_in" if key_u == "PUSHIN" else "punch_in"
                    for part in [p.strip() for p in val_s.split("|") if p.strip()]:
                        pl = part.lower().replace("-", "_").replace(" ", "_")
                        if pl in ("off", "none", "no"):
                            directives["zoom_style"] = "off"
                        elif pl in ("push", "push_in", "slow", "smooth", "dramatic"):
                            directives["zoom_style"] = "push_in"
                        elif pl in ("punch", "punch_in", "snap", "cut", "hard"):
                            directives["zoom_style"] = "punch_in"
                        else:
                            try:
                                val_f = float(pl.rstrip("x"))
                                if 1.04 <= val_f <= 1.32:
                                    directives["zoom_scale"] = round(val_f, 3)
                            except ValueError:
                                pass
                elif key_u == "SFX":
                    directives["sfx_query"] = val_s
                elif key_u in ("TRANSITION", "TRANS", "FX"):
                    directives["transition"] = _normalize_transition(val_s)
                elif key_u == "LAYOUT":
                    lv = val_s.lower().replace("-", "_").replace(" ", "_")
                    if lv in ("split_top", "split_screen", "split", "top_bottom"):
                        directives["layout"] = "split_top"
                    elif lv in ("talking_head", "commentary", "green_screen"):
                        directives["layout"] = "talking_head"
                    else:
                        directives["layout"] = "pip_top" if "pip" in lv else "full"
                elif key_u in ("BGM", "MUSIC"):
                    directives["bgm_query"] = val_s
                    global_bgm_query = val_s
                elif key_u == "HUD":
                    hud_v = val_s.lower().replace("-", "_").replace(" ", "_")
                    directives["hud"] = hud_v
                    global_hud = hud_v
                elif key_u in ("BRAND", "BRANDSTYLE", "PRODUCTBRAND"):
                    bs = val_s.strip().lower().replace("-", "_").replace(" ", "_")
                    if bs in BRAND_TRANSITION_PROFILES:
                        global_brand_style = bs
                elif key_u == "HOOKCARD":
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    lines_part = parts[0] if parts else ""
                    if lines_part.lower() in ("off", "none", "no"):
                        directives["no_hook_card"] = True
                        continue
                    sub_text = ""
                    sub_color = "red"
                    card_theme = "white"
                    card_size = 60
                    for p in parts[1:]:
                        pl = p.lower()
                        if pl.startswith("sub:"):
                            sub_text = p.split(":", 1)[1].strip()
                        elif pl.startswith("theme:"):
                            card_theme = p.split(":", 1)[1].strip().lower()
                        elif pl.startswith("size:"):
                            try:
                                card_size = max(40, min(80, int(float(p.split(":", 1)[1].strip()))))
                            except ValueError:
                                pass
                        elif pl.startswith("color:"):
                            sub_color = p.split(":", 1)[1].strip().lower()
                        elif pl in ("white", "dark", "black", "yellow"):
                            card_theme = pl
                        elif not sub_text:
                            sub_text = p
                    directives["overlays"].append({
                        "type": "hook_banner",
                        "lines": [ln.strip() for ln in lines_part.split("/") if ln.strip()],
                        "theme": card_theme,
                        "font_size": card_size,
                        "sub_text": sub_text,
                        "sub_color": sub_color,
                    })
                elif key_u in ("CARD", "PILLSTACK", "PILLS"):
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    progressive = False
                    items = []
                    for i_p, p in enumerate(parts):
                        if p.lower() in ("progressive", "reveal", "step"):
                            progressive = True
                            continue
                        default_c = "white" if i_p == 0 else "black"
                        items.append(_parse_pill_item(p, default_color=default_c))
                    if items:
                        directives["overlays"].append({
                            "type": "pill_stack",
                            "items": items,
                            "progressive": progressive,
                        })
                elif key_u in ("CHECK", "CHECKLIST"):
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    progressive = False
                    items = []
                    for p in parts:
                        if p.lower() in ("progressive", "reveal", "step"):
                            progressive = True
                        else:
                            items.append(p)
                    if items:
                        directives["overlays"].append({
                            "type": "checklist",
                            "items": items,
                            "progressive": progressive,
                        })
                elif key_u in ("SCOREBOARD", "COMPARE", "TABLE"):
                    progressive = False
                    raw_rows = [r.strip() for r in val_s.split(";") if r.strip()]
                    rows = []
                    for r in raw_rows:
                        if r.lower() in ("progressive", "reveal", "step"):
                            progressive = True
                            continue
                        cols = [c.strip() for c in r.split("|") if c.strip()]
                        if len(cols) >= 2:
                            status = cols[2].lower() if len(cols) >= 3 else "none"
                            val_color = cols[3].lower() if len(cols) >= 4 else "red"
                            rows.append({
                                "label": cols[0],
                                "value": cols[1],
                                "status": status,
                                "value_color": val_color,
                            })
                    if rows:
                        directives["overlays"].append({
                            "type": "scoreboard",
                            "rows": rows,
                            "progressive": progressive,
                        })
                elif key_u == "STICKER":
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    if parts:
                        pill = _parse_pill_item(parts[0], default_color="white")
                        pos = "upper"
                        for mod in parts[1:]:
                            ml = mod.lower()
                            if ml.startswith("pos:"):
                                pos = ml.split(":", 1)[1].strip()
                            elif ml in ("top", "upper", "middle", "lower", "bottom"):
                                pos = ml
                            elif ml in ("sm", "md", "lg"):
                                pill["size"] = ml
                        directives["overlays"].append({
                            "type": "sticker",
                            "text": pill["text"],
                            "color": pill["color"],
                            "size": pill["size"],
                            "position": pos,
                        })
                elif key_u == "HIGHLIGHT":
                    nums = [float(x) for x in re.findall(r"[0-9]*\.?[0-9]+", val_s)]
                    if len(nums) >= 4:
                        directives["overlays"].append({
                            "type": "highlight_box",
                            "x": nums[0],
                            "y": nums[1],
                            "w": nums[2],
                            "h": nums[3],
                        })
                elif key_u in ("EDITORIALHOOK", "EXPLAINERHOOK", "TITLEHOOK"):
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    lines_part = parts[0] if parts else ""
                    sub_text = ""
                    sub_color = "#F4DF95"
                    for p in parts[1:]:
                        pl = p.lower()
                        if pl.startswith("sub:"):
                            sub_text = p.split(":", 1)[1].strip()
                        elif pl.startswith("color:"):
                            sub_color = p.split(":", 1)[1].strip()
                        elif not sub_text:
                            sub_text = p
                    directives["overlays"].append({
                        "type": "editorial_hook",
                        "lines": [ln.strip() for ln in lines_part.split("/") if ln.strip()],
                        "sub_text": sub_text,
                        "sub_color": sub_color,
                    })
                elif key_u in ("STEP", "STEPHEADER", "HEADER"):
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    sparkle = any(p.lower() in ("sparkle", "sparkles", "star", "stars") for p in parts[1:])
                    lines_part = parts[0] if parts else ""
                    if lines_part:
                        directives["overlays"].append({
                            "type": "step_header",
                            "lines": [ln.strip() for ln in lines_part.split("/") if ln.strip()],
                            "sparkle": sparkle,
                        })
                elif key_u in ("FORMULA", "SWATCH", "COMBO", "PAIRING"):
                    tokens = _parse_formula_tokens(val_s)
                    if tokens:
                        directives["overlays"].append({
                            "type": "formula_row",
                            "tokens": tokens,
                        })
                elif key_u in ("CARDS", "MEDIACARDS", "PHOTOCARDS", "COLLAGE"):
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    layout = "single_card"
                    img_queries: list[str] = []
                    progressive = False
                    label = ""
                    layout_aliases = {
                        "single": "single_card",
                        "single_card": "single_card",
                        "dual": "dual_cards",
                        "dual_cards": "dual_cards",
                        "pair": "dual_cards",
                        "collage": "collage_3",
                        "collage3": "collage_3",
                        "collage_3": "collage_3",
                        "cluster": "float_cluster",
                        "float_cluster": "float_cluster",
                    }
                    for p in parts:
                        pl = p.lower()
                        if pl in layout_aliases:
                            layout = layout_aliases[pl]
                        elif pl in ("progressive", "reveal", "step"):
                            progressive = True
                        elif pl.startswith("label:"):
                            label = p.split(":", 1)[1].strip()
                        else:
                            img_queries.extend([q.strip() for q in p.split(",") if q.strip()])
                    if img_queries:
                        directives["overlays"].append({
                            "type": "media_cards",
                            "layout": layout,
                            "image_queries": img_queries,
                            "label": label,
                            "progressive": progressive,
                        })
                elif key_u in ("TITLE", "ANIMTITLE", "TEXTANIM", "LOWERTHIRD"):
                    # [TITLE: Headline | sub: Tagline | pos: lower_left|center|upper | style: badge|clean | anim: slide_up|fade]
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    title_txt = parts[0] if parts else ""
                    sub_txt = ""
                    pos = ""
                    style = "badge"
                    accent = "#F59E0B"
                    anim = "slide_up"
                    for p in parts[1:]:
                        pl = p.lower()
                        if pl.startswith("sub:"):
                            sub_txt = p.split(":", 1)[1].strip()
                        elif pl.startswith("pos:"):
                            pos = pl.split(":", 1)[1].strip()
                        elif pl.startswith("style:"):
                            style = pl.split(":", 1)[1].strip()
                        elif pl.startswith("accent:") or pl.startswith("color:"):
                            accent = p.split(":", 1)[1].strip()
                        elif pl.startswith("anim:"):
                            anim = pl.split(":", 1)[1].strip()
                        elif pl in ("lower_left", "lower_right", "center", "upper"):
                            pos = pl
                        elif pl in ("badge", "clean"):
                            style = pl
                        elif pl in ("slide_up", "fade", "fade_slide"):
                            anim = pl
                        elif not sub_txt:
                            sub_txt = p
                    if title_txt or sub_txt:
                        ov_d = {
                            "type": "animated_title",
                            "title": title_txt,
                            "sub_text": sub_txt,
                            "style": style,
                            "accent": accent,
                            "animate": anim,
                        }
                        if pos:
                            ov_d["position"] = pos
                        directives["overlays"].append(ov_d)
                elif key_u in ("SBVCARD", "SBVTEXT", "LUXURYCARD", "COMMERCIALCARD"):
                    # [SBV_CARD: Five ingredients. / One formula. | pos: upper_left | theme: dark | gold: 20,000 FU | scrim]
                    parts = [p.strip() for p in val_s.split("|") if p.strip()]
                    sec_part = parts[0] if parts else ""
                    pos = "left"
                    theme = "auto"
                    gold_items: list[str] = []
                    scrim = True
                    rule = True
                    for p in parts[1:]:
                        pl = p.lower()
                        if pl.startswith("pos:"):
                            pos = pl.split(":", 1)[1].strip()
                        elif pl.startswith("theme:"):
                            theme = pl.split(":", 1)[1].strip()
                        elif pl.startswith("gold:"):
                            gold_items.extend([g.strip() for g in p.split(":", 1)[1].split(",") if g.strip()])
                        elif pl in ("left", "upper_left", "right", "lower_left", "center"):
                            pos = pl
                        elif pl in ("dark", "light", "auto"):
                            theme = pl
                        elif pl in ("scrim", "gradient"):
                            scrim = True
                        elif pl in ("no_scrim", "noscrim"):
                            scrim = False
                        elif pl in ("no_rule", "norule"):
                            rule = False
                    sections = [s.strip() for s in sec_part.split("/") if s.strip()]
                    if sections:
                        directives["overlays"].append({
                            "type": "sbv_card",
                            "sections": sections,
                            "position": pos,
                            "theme": theme,
                            "gold": gold_items,
                            "scrim": scrim,
                            "rule": rule,
                            "animate": "sbv_fade",
                        })

        spoken_text = re.sub(r"\[[^\]]+\]", " ", raw_ln)
        spoken_text = re.sub(r"\s+", " ", spoken_text).strip()
        if not spoken_text:
            # Pure global directive line (e.g. [BGM: upbeat], [HUD: glasses_rec])
            if directives["bgm_query"] and beats:
                beats[-1]["directives"]["bgm_query"] = directives["bgm_query"]
            if directives["overlays"] and beats:
                beats[-1]["directives"]["overlays"].extend(directives["overlays"])
            continue

        if not btype:
            ratio = idx / max(1, len(lines) - 1) if len(lines) > 1 else 0.0
            if idx == 0:
                btype = "HOOK"
            elif ratio < 0.35:
                btype = "PROBLEM"
            elif ratio < 0.72:
                btype = "DEMO"
            elif ratio < 0.9:
                btype = "PROOF"
            else:
                btype = "CTA"

        beats.append({
            "id": f"beat-{len(beats) + 1}",
            "type": btype,
            "text": spoken_text,
            "keywords": _extract_keywords(spoken_text),
            "directives": directives,
            "global_bgm_query": global_bgm_query,
            "global_hud": global_hud,
            "global_brand_style": global_brand_style,
        })

    return beats


def _extract_keywords(text: str) -> list[str]:
    stop = {
        "the", "and", "for", "with", "this", "that", "your", "you", "are", "was", "have",
        "from", "just", "like", "into", "about", "what", "when", "how", "our", "its", "get",
    }
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    out = []
    for w in words:
        if len(w) >= 3 and w not in stop and w not in out:
            out.append(w)
    return out


def _align_beats_to_captions(
    beats: list[dict],
    captions: list[dict],
    edited_duration: float,
) -> list[dict]:
    """Align each script beat to its exact [start, end] window on the edited timeline."""
    if not beats:
        return []

    if not captions or edited_duration <= 0:
        step = max(1.5, edited_duration / max(1, len(beats)))
        aligned = []
        for i, b in enumerate(beats):
            s = round(i * step, 3)
            e = round(min(edited_duration, (i + 1) * step), 3)
            aligned.append({**b, "start": s, "end": e})
        return aligned

    # Monotonic alignment of each beat against caption spans
    n_caps = len(captions)
    cap_cursor = 0
    aligned = []

    for b_idx, beat in enumerate(beats):
        remaining_beats = len(beats) - b_idx
        max_start_cap = max(cap_cursor, n_caps - remaining_beats)

        beat_tokens = set(re.findall(r"[a-z0-9]+", beat["text"].lower()))
        best_start = cap_cursor
        best_score = -1.0

        search_end = min(n_caps, max_start_cap + 4)
        for c_i in range(cap_cursor, search_end):
            # Compare beat against a rolling 2-4 caption window starting at c_i
            window_txt = " ".join(captions[j]["text"] for j in range(c_i, min(n_caps, c_i + 4))).lower()
            win_tokens = set(re.findall(r"[a-z0-9]+", window_txt))
            overlap = len(beat_tokens & win_tokens) / max(1, len(beat_tokens))
            seq_ratio = SequenceMatcher(None, beat["text"].lower()[:80], window_txt[:90]).ratio()
            # Slight preference for staying close to expected proportional position
            expected_i = int((b_idx / len(beats)) * n_caps)
            pos_penalty = abs(c_i - expected_i) * 0.03
            score = overlap * 1.4 + seq_ratio - pos_penalty
            if score > best_score:
                best_score = score
                best_start = c_i

        # Estimate end caption index for this beat based on word count
        beat_word_count = max(2, len(beat["text"].split()))
        accum_words = 0
        end_cap = best_start
        while end_cap < n_caps - (remaining_beats - 1):
            accum_words += len(captions[end_cap]["text"].split())
            if accum_words >= beat_word_count or end_cap >= n_caps - remaining_beats:
                break
            end_cap += 1

        t_start = float(captions[best_start]["start"])
        t_end = float(captions[end_cap]["end"])
        aligned.append({
            **beat,
            "start": round(t_start, 3),
            "end": round(max(t_start + 0.8, t_end), 3),
        })
        cap_cursor = min(n_caps - 1, end_cap + 1)

    return aligned


def _score_broll_match(query_tokens: set[str], beat_type: str, clip: dict) -> float:
    clip_tags = set(clip.get("tags") or [])
    clip_name_tokens = set(re.findall(r"[a-zA-Z0-9]+", clip.get("name", "").lower()))
    all_clip = clip_tags | clip_name_tokens

    direct = len(query_tokens & all_clip) * 3.5
    beat_syns = ECOM_SYNONYMS.get(beat_type.lower(), set())
    syn_hits = len(beat_syns & all_clip) * 1.4
    partial = 0.0
    for q in query_tokens:
        for c in all_clip:
            if len(q) >= 3 and (q in c or c in q):
                partial += 1.5
    return direct + syn_hits + partial


def _optional_cloud_cue_plan(
    beats: list[dict],
    captions: list[dict],
    broll_pool: list[dict],
    script_text: str,
    settings: dict,
) -> list[dict] | None:
    """Optionally call Gemini or OpenAI to refine script-directed B-roll placements."""
    provider = settings.get("ai_provider", "local")
    if provider == "local" or not broll_pool or not captions:
        return None

    beat_summary = [
        {"type": b["type"], "start": b["start"], "end": b["end"], "text": b["text"], "directives": b.get("directives")}
        for b in beats
    ]
    broll_summary = [{"id": b["id"], "name": b["name"], "tags": b["tags"][:8], "duration": b["duration"]} for b in broll_pool[:40]]
    prompt = (
        "You are an expert e-commerce UGC/SBV director. Follow the provided script beats and any inline directives strictly. "
        "Return ONLY a JSON array of B-roll placements: "
        '[{"start": number, "end": number, "broll_id": string, "layout": "full"|"pip_top", "transition": "slideleft"|"slideright"|"wipeleft"|"fade"|"fadewhite"|"zoomin", "reason": string}].\n'
        f"Aligned Script Beats:\n{json.dumps(beat_summary)}\n"
        f"Available B-roll:\n{json.dumps(broll_summary)}"
    )

    try:
        if provider == "gemini" and settings.get("gemini_api_key"):
            key = settings["gemini_api_key"].strip()
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                timeout=20,
            )
            if resp.ok:
                raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return parsed
        elif provider == "openai" and settings.get("openai_api_key"):
            key = settings["openai_api_key"].strip()
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.25,
                },
                timeout=20,
            )
            if resp.ok:
                raw = resp.json()["choices"][0]["message"]["content"]
                m = re.search(r"\[[\s\S]*\]", raw)
                if m:
                    return json.loads(m.group(0))
    except Exception:
        return None
    return None


def _pick_sfx(sfx_pool: list[dict], keywords: list[str], fallback_idx: int = 0) -> dict | None:
    if not sfx_pool:
        return None
    best = None
    best_score = -1
    for item in sfx_pool:
        name_l = item["name"].lower()
        score = sum(3 for kw in keywords if kw in name_l)
        if score > best_score:
            best_score = score
            best = item
    if best_score > 0 and best:
        return best
    return sfx_pool[fallback_idx % len(sfx_pool)]


_IMPORTANT_PHRASE_PATTERNS = [
    re.compile(
        r"\b(here'?s the thing|the real reason|nobody tells you|nobody talks about|the secret|"
        r"turns out|that'?s why|game changer|blew my mind|changed everything|the crazy part|"
        r"truth is|most people|stop scrolling|wait until|listen closely|here'?s how|here'?s why|"
        r"this actually|i was shocked|never again|best part|trust me|save this|make sure|"
        r"remember this|watch how|the trick is|this one|you need to|don'?t miss)\b",
        re.I,
    ),
]
_IMPORTANT_NUM_RE = re.compile(
    r"(\$\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*\s*(?:%|percent|days?|weeks?|months?|hours?|minutes?|seconds?|times?|bucks|dollars|x)\b)",
    re.I,
)
_IMPORTANT_EMPHASIS_WORDS = {
    "actually", "literally", "honestly", "immediately", "instantly", "finally",
    "exact", "expensive", "obsessed", "insane", "unreal", "zero", "never",
    "secret", "shocked", "proven", "cravings", "signal", "mistake", "wrong",
}


def _score_important_phrase(text: str, beat_type: str = "") -> tuple[float, str]:
    """Score spoken text for UGC emphasis zoom-in worthiness (returns (score, reason))."""
    txt = str(text or "").strip()
    if not txt or len(txt.split()) < 3:
        return 0.0, ""
    score = 0.0
    reasons: list[str] = []
    for rx in _IMPORTANT_PHRASE_PATTERNS:
        m = rx.search(txt)
        if m:
            score += 3.2
            reasons.append(f"phrase '{m.group(0)}'")
            break
    m_num = _IMPORTANT_NUM_RE.search(txt)
    if m_num:
        score += 2.6
        reasons.append(f"metric '{m_num.group(0)}'")
    toks = set(re.findall(r"[a-z']+", txt.lower()))
    hits = sorted(toks & _IMPORTANT_EMPHASIS_WORDS)
    if hits:
        score += min(2.4, 1.3 * len(hits))
        reasons.append(f"emphasis '{hits[0]}'")
    if beat_type in ("HOOK", "PROOF", "CTA"):
        score += 0.6
    return score, ", ".join(reasons)


def _overlaps_visual_cover(t0: float, t1: float, broll_track: list[dict]) -> bool:
    """Return True if a full-screen B-roll, talking-head, or split-screen covers [t0, t1]."""
    for b in broll_track:
        lay = str(b.get("layout", "full")).lower()
        if lay in ("full", "talking_head", "split_top", "split_screen", "split"):
            ov = min(t1, float(b["end"])) - max(t0, float(b["start"]))
            if ov > 0.25:
                return True
    return False


def _build_emphasis_zoom_track(
    beats: list[dict],
    captions: list[dict],
    broll_track: list[dict],
    edited_duration: float,
    mode: str,
) -> list[dict]:
    """Build tasteful, phrase-driven emphasis zoom-ins for important spoken moments (especially UGC).

    - Honors explicit [ZOOM] / [ZOOM: punch|push | 1.14] / [ZOOM: off] directives on any beat.
    - Auto-detects high-importance spoken phrases (hooks, reveals, truth bombs, numbers/proof)
      in UGC modes (organic_ugc, explainer_ugc, ugc) & cut_video — NEVER auto-enabled in luxury SBV.
    - Enforces senior-editor restraint: >=4.5s cooldown, 1.4-3.2s hold, skips B-roll covered spans.
    """
    is_sbv = mode == "sbv"
    is_ugc_family = mode in ("organic_ugc", "explainer_ugc", "ugc")
    default_style = "punch_in" if is_ugc_family else "push_in"
    default_scale = 1.14 if default_style == "punch_in" else 1.12

    zoom_track: list[dict] = []
    used_spans: list[tuple[float, float]] = []

    def _can_place(s: float, e: float, min_gap: float = 4.2) -> bool:
        if e - s < 1.0 or s < 0.0 or e > edited_duration + 0.05:
            return False
        if _overlaps_visual_cover(s, e, broll_track):
            return False
        for us, ue in used_spans:
            if not (e + min_gap <= us or s >= ue + min_gap):
                return False
        return True

    # 1. Explicit [ZOOM] directives always win (respecting [ZOOM: off] opt-outs!)
    opted_out_spans: list[tuple[float, float]] = []
    for b in beats:
        dirs = b.get("directives", {})
        z_st = str(dirs.get("zoom_style", "") or "").lower()
        bs, be = float(b.get("start", 0.0)), float(b.get("end", 0.0))
        if z_st == "off":
            opted_out_spans.append((bs, be))
            continue
        if z_st in ("punch_in", "push_in"):
            z_e = min(edited_duration, max(bs + 1.2, min(be, bs + 3.6)))
            if not _overlaps_visual_cover(bs, z_e, broll_track):
                zoom_track.append({
                    "id": f"zoom-{len(zoom_track) + 1}",
                    "start": round(bs, 3),
                    "end": round(z_e, 3),
                    "style": z_st,
                    "scale": float(dirs.get("zoom_scale", default_scale)),
                    "reason": f"Explicit [{z_st}] on {b.get('text', '')[:36]}",
                })
                used_spans.append((bs, z_e))

    # 2. Automatic important-phrase detection (enabled for UGC & cut_video; never auto-added on silent SBV)
    if is_sbv or edited_duration < 3.5:
        zoom_track.sort(key=lambda x: x["start"])
        return zoom_track

    max_auto = max(1, min(6, int(round(edited_duration / 6.5))))
    candidates: list[tuple[float, float, float, str, str]] = []  # (score, start, end, text, reason)

    if beats:
        for b in beats:
            dirs = b.get("directives", {})
            if dirs.get("zoom_style"):
                continue
            bs, be = float(b.get("start", 0.0)), float(b.get("end", 0.0))
            if any(not (be <= os_ or bs >= oe_) for os_, oe_ in opted_out_spans):
                continue
            sc, reason = _score_important_phrase(b.get("text", ""), b.get("type", ""))
            if sc >= 2.2:
                # Focus tightly on the 1.4-2.6s punch of the important phrase
                z_e = min(be, bs + 2.6)
                if z_e - bs >= 1.1:
                    candidates.append((sc, bs, z_e, b.get("text", "")[:42], reason))
    elif captions:
        # Unscripted UGC: scan rolling 2-caption spoken phrases from Whisper
        for i in range(0, len(captions), 2):
            chunk = captions[i:i + 2]
            phrase = " ".join(c.get("text", "") for c in chunk).strip()
            cs = float(chunk[0]["start"])
            ce = min(float(chunk[-1]["end"]), cs + 2.6)
            sc, reason = _score_important_phrase(phrase, "HOOK" if i == 0 else "")
            if sc >= 2.4 and (ce - cs) >= 1.1:
                candidates.append((sc, cs, ce, phrase[:42], reason))

    candidates.sort(key=lambda x: x[0], reverse=True)
    auto_added = 0
    for sc, cs, ce, txt, reason in candidates:
        if auto_added >= max_auto:
            break
        if _can_place(cs, ce, min_gap=2.8):
            zoom_track.append({
                "id": f"zoom-{len(zoom_track) + 1}",
                "start": round(cs, 3),
                "end": round(ce, 3),
                "style": default_style,
                "scale": default_scale,
                "reason": f"Important phrase ({reason}): {txt}",
            })
            used_spans.append((cs, ce))
            auto_added += 1

    zoom_track.sort(key=lambda x: x["start"])
    return zoom_track


def build_auto_edit_plan(
    project: dict,
    library: dict,
    settings: dict,
) -> dict:
    """Create B-roll, transition, SFX, and BGM timeline tracks directed by the provided script."""
    mode = project.get("mode", "ugc")
    is_organic = mode == "organic_ugc"
    is_explainer = mode == "explainer_ugc"
    is_sbv = mode == "sbv"
    is_cut_video = mode == "cut_video"
    is_clean_style = is_organic or is_explainer
    mute_audio = bool(project.get("mute_audio", is_sbv))
    script_text = project.get("script", "")
    captions = project.get("captions", [])
    segments = [s for s in project.get("segments", []) if s.get("enabled", True)]
    edited_duration = float(project.get("edited_duration") or 0.0)
    if edited_duration <= 0 and segments:
        edited_duration = float(segments[-1]["timeline_end"])

    raw_beats = parse_script_beats(script_text, mode=mode)
    beats = _align_beats_to_captions(raw_beats, captions, edited_duration)

    # Resolve product brand transition profile (explicit project/script tag or inferred from brand/product copy)
    req_brand = str(project.get("brand_style") or "").strip().lower()
    if not req_brand or req_brand == "auto":
        req_brand = next((b.get("global_brand_style") for b in beats if b.get("global_brand_style")), "")
    if req_brand not in BRAND_TRANSITION_PROFILES:
        req_brand = infer_brand_style(script_text + " " + " ".join(c.get("text", "") for c in captions), project.get("name", ""), mode=mode)
    brand_profile = BRAND_TRANSITION_PROFILES[req_brand]
    brand_primary_tr = brand_profile["primary_transition"]
    brand_secondary_tr = brand_profile["secondary_transition"]
    brand_tr_dur = float(brand_profile["transition_duration"])
    brand_accent = brand_profile["accent"]
    broll_pool = list(project.get("uploaded_broll", [])) + list(library.get("broll", []))
    sfx_pool = list(project.get("uploaded_sfx", [])) + list(library.get("sfx", []))
    music_pool = list(project.get("uploaded_music", [])) + list(library.get("music", []))

    # 1. Script-directed B-roll placements
    broll_track: list[dict] = []
    cloud_plan = _optional_cloud_cue_plan(beats, captions, broll_pool, script_text, settings)

    if cloud_plan:
        broll_by_id = {b["id"]: b for b in broll_pool}
        for idx, cue in enumerate(cloud_plan):
            b_item = broll_by_id.get(cue.get("broll_id"))
            if not b_item:
                continue
            start = max(0.0, min(edited_duration - 0.5, float(cue.get("start", 0.0))))
            end = min(edited_duration, max(start + 0.9, float(cue.get("end", start + 2.2))))
            broll_track.append({
                "id": f"broll-{idx + 1}",
                "asset_id": b_item["id"],
                "name": b_item["name"],
                "path": b_item["path"],
                "start": round(start, 3),
                "end": round(end, 3),
                "clip_offset": 0.0,
                "layout": cue.get("layout", "full"),
                "transition": cue.get("transition", "slideleft"),
                "reason": cue.get("reason", "Script beat match"),
                "mute_broll": True,
            })
    elif broll_pool and edited_duration >= 1.5:
        used_asset_ids: set[str] = set()
        if beats:
            # Build B-roll directly from aligned script beats & explicit [BROLL:] directives
            last_end = 0.0
            for idx, beat in enumerate(beats):
                dirs = beat.get("directives", {})
                if dirs.get("force_aroll"):
                    continue

                has_explicit_broll = bool(dirs.get("broll_query")) or (dirs.get("layout") in ("talking_head", "split_top"))
                if any(o.get("type") == "media_cards" for o in dirs.get("overlays", [])) and not has_explicit_broll:
                    continue
                # In UGC / organic_ugc / explainer_ugc mode, keep the HOOK on creator A-roll unless [BROLL:] is explicit
                if beat["type"] == "HOOK" and mode in ("ugc", "organic_ugc", "explainer_ugc") and not has_explicit_broll:
                    continue
                # In SBV mode without explicit directives, focus B-roll on PROBLEM, DEMO, PROOF (and CTA if available)
                if not has_explicit_broll and beat["type"] == "HOOK" and len(beats) >= 3 and idx == 0:
                    continue

                t_start = round(max(last_end + 0.15 if last_end > 0 else 0.0, beat["start"]), 3)
                if t_start >= edited_duration - 0.6:
                    break

                query_tokens = set(beat.get("keywords") or [])
                if has_explicit_broll:
                    query_tokens = set(_extract_keywords(dirs["broll_query"])) | set(
                        re.findall(r"[a-z0-9]+", dirs["broll_query"].lower())
                    )

                scored = []
                for b in broll_pool:
                    sc = _score_broll_match(query_tokens, beat["type"], b)
                    if b["id"] not in used_asset_ids:
                        sc += 4.5
                    scored.append((sc, b))
                scored.sort(key=lambda x: x[0], reverse=True)
                chosen = scored[0][1]
                used_asset_ids.add(chosen["id"])

                beat_len = max(1.1, beat["end"] - t_start)
                proj_broll_layout = str(project.get("default_broll_layout") or "").strip().lower()
                if proj_broll_layout in ("auto", ""):
                    proj_broll_layout = ""
                eff_layout_hint = dirs.get("layout") or proj_broll_layout
                is_th_or_img = (eff_layout_hint in ("talking_head", "split_top")) or (chosen.get("media_type") == "image")
                max_dur = beat_len if is_th_or_img else min(float(chosen.get("duration") or 3.2), beat_len)
                t_end = round(min(edited_duration - 0.05, t_start + max(1.0, max_dur)), 3)
                if t_end - t_start < 0.7:
                    continue

                if is_clean_style:
                    default_tr = "cut"
                elif is_sbv:
                    # Brand-driven Amazon SBV transitions (e.g. luxury->fade/fadeblack, clinical->wipeleft/fadewhite, tech->slideleft/wipeleft)
                    default_tr = brand_secondary_tr if (beat["type"] in ("PROOF", "CTA") and idx > 0) else brand_primary_tr
                elif is_cut_video:
                    # Brand-driven creative Cut Video pacing
                    default_tr = brand_secondary_tr if (idx % 2 == 1) else brand_primary_tr
                else:
                    default_tr = BEAT_DEFAULT_TRANSITION.get(beat["type"], brand_primary_tr)
                transition = dirs.get("transition") or default_tr
                default_layout = (
                    proj_broll_layout if proj_broll_layout
                    else (
                        "card_center" if is_explainer
                        else ("full" if (is_organic or is_sbv) else ("pip_top" if (beat["type"] == "PROOF" and mode in ("ugc", "cut_video")) else "full"))
                    )
                )
                layout = dirs.get("layout") or default_layout
                reason = f"[{beat['type']}] {dirs['broll_query']}" if dirs.get("broll_query") else f"[{beat['type']}] {beat['text'][:34]}"

                broll_entry = {
                    "id": f"broll-{len(broll_track) + 1}",
                    "asset_id": chosen["id"],
                    "name": chosen["name"],
                    "path": chosen["path"],
                    "start": t_start,
                    "end": t_end,
                    "clip_offset": 0.0,
                    "layout": layout,
                    "transition": transition,
                    "transition_duration": brand_tr_dur,
                    "reason": reason,
                    "mute_broll": True,
                }
                if layout == "talking_head":
                    broll_entry["talking_head_pos"] = dirs.get("talking_head_pos", "bottom_right")
                    broll_entry["talking_head_scale"] = float(dirs.get("talking_head_scale", 0.44))
                    if dirs.get("talking_head_source"):
                        broll_entry["talking_head_source"] = dirs["talking_head_source"]
                broll_track.append(broll_entry)
                last_end = t_end
        elif captions:
            # No script provided: fall back to caption-interval B-roll placement
            start_cursor = 1.4 if edited_duration > 4.5 else 0.4
            step = max(2, len(captions) // max(2, min(5, len(broll_pool) + 1)))
            last_end = 0.0
            for i in range(0, len(captions), step):
                c = captions[i]
                if c["start"] < start_cursor or c["start"] < last_end + 0.8:
                    continue
                if c["start"] >= edited_duration - 1.0:
                    break
                kw = set(_extract_keywords(c["text"]))
                scored = sorted(
                    ((_score_broll_match(kw, "DEMO", b) + (5.0 if b["id"] not in used_asset_ids else 0.0), b) for b in broll_pool),
                    key=lambda x: x[0],
                    reverse=True,
                )
                chosen = scored[0][1]
                used_asset_ids.add(chosen["id"])
                t_end = round(min(edited_duration - 0.2, c["start"] + min(2.8, float(chosen.get("duration") or 2.4))), 3)
                proj_broll_layout = str(project.get("default_broll_layout") or "").strip().lower()
                unscripted_layout = proj_broll_layout if proj_broll_layout not in ("", "auto") else ("card_center" if is_explainer else "full")
                broll_track.append({
                    "id": f"broll-{len(broll_track) + 1}",
                    "asset_id": chosen["id"],
                    "name": chosen["name"],
                    "path": chosen["path"],
                    "start": round(c["start"], 3),
                    "end": t_end,
                    "clip_offset": 0.0,
                    "layout": unscripted_layout,
                    "transition": "cut" if is_clean_style else brand_primary_tr,
                    "transition_duration": brand_tr_dur,
                    "reason": c["text"][:36],
                    "mute_broll": True,
                })
                last_end = t_end

    # 2. Transitions on script beat boundaries & A-roll cuts (disabled in organic_ugc, explainer_ugc, and smooth SBV)
    transitions_track: list[dict] = []
    if not is_clean_style and not is_sbv:
        for idx, seg in enumerate(segments):
            if idx == 0:
                continue
            t_pos = seg["timeline_start"]
            near_broll = any(abs(b["start"] - t_pos) < 0.45 or abs(b["end"] - t_pos) < 0.45 for b in broll_track)
            if not near_broll and idx % 2 == 1:
                transitions_track.append({
                    "id": f"tr-{len(transitions_track) + 1}",
                    "time": t_pos,
                    "type": "zoomin" if idx % 4 == 1 else "cut",
                    "duration": 0.25,
                })

    # 2b. Native Organic UGC sticker & HUD overlays track
    overlays_track: list[dict] = list(project.get("overlays_track") or [])
    hud_variant = str(project.get("hud_variant") or "").strip().lower()
    if not hud_variant:
        hud_variant = next((b.get("global_hud") for b in beats if b.get("global_hud")), "")
    if hud_variant and edited_duration > 0.2:
        if not any(o.get("type") == "hud_rec" for o in overlays_track):
            overlays_track.append({
                "id": f"ov-hud-{len(overlays_track) + 1}",
                "type": "hud_rec",
                "variant": hud_variant,
                "label": "REC",
                "start": 0.0,
                "end": round(edited_duration, 3),
            })

    def _resolve_media_card_path(q: str) -> str:
        from pathlib import Path as _P
        qp = _P(q)
        if qp.exists():
            return str(qp.resolve())
        q_low = q.lower()
        q_toks = set(re.findall(r"[a-z0-9]+", q_low))
        best_p = ""
        best_s = -1.0
        for asset in broll_pool:
            name_l = str(asset.get("name", "")).lower()
            score = 0.0
            if q_low in name_l or name_l.startswith(q_low):
                score += 10.0
            tags = set(asset.get("tags") or []) | set(re.findall(r"[a-z0-9]+", name_l))
            score += len(q_toks & tags) * 3.0
            if asset.get("media_type") == "image":
                score += 1.5
            if score > best_s:
                best_s = score
                best_p = str(asset.get("path", ""))
        return best_p if best_s > 0 else ""

    for beat in beats:
        for ov in beat.get("directives", {}).get("overlays", []):
            ov_copy = dict(ov)
            if ov_copy.get("type") == "media_cards" and not ov_copy.get("images"):
                resolved_imgs = [p for q in ov_copy.get("image_queries", []) if (p := _resolve_media_card_path(q))]
                if not resolved_imgs:
                    continue
                ov_copy["images"] = resolved_imgs
            overlays_track.append({
                "id": f"ov-{len(overlays_track) + 1}",
                **ov_copy,
                "start": beat["start"],
                "end": beat["end"],
            })

    # Auto-generate big, easy-to-read Hook Text Card at t=0.0s for UGC (unless explicit hook card or [NO_HOOK_CARD] given)
    no_hook_card = any(b.get("directives", {}).get("no_hook_card") for b in beats)
    has_hook_overlay = any(o.get("type") in ("hook_banner", "editorial_hook") for o in overlays_track)
    if mode in ("organic_ugc", "ugc") and not has_hook_overlay and not no_hook_card and project.get("burn_subtitles", True) and edited_duration >= 1.5:
        hook_beat = next((b for b in beats if b.get("type") == "HOOK"), beats[0] if beats else None)
        if hook_beat and str(hook_beat.get("text") or "").strip():
            raw_hook = str(hook_beat["text"]).strip()
            hook_end = round(min(edited_duration, max(2.4, min(3.4, float(hook_beat.get("end", 3.0))))), 3)
        elif captions:
            hook_caps = [c for c in captions if float(c["start"]) < 2.8][:4]
            raw_hook = " ".join(str(c.get("text", "")).strip() for c in hook_caps).strip()
            hook_end = round(min(edited_duration, max(2.4, min(3.4, float(hook_caps[-1]["end"]) if hook_caps else 2.8))), 3)
        else:
            raw_hook, hook_end = "", 0.0

        if raw_hook:
            # Strip weak filler prefixes ("So", "Um", "Okay so") and keep a punchy, fast-reading <=10-word hook card
            cleaned = re.sub(r"^(?:okay\s+so|ok\s+so|so\s+um|um|uh|so|hey\s+guys)[,\s]+", "", raw_hook, flags=re.I).strip()
            words_h = cleaned.split()
            if words_h:
                hook_line = " ".join(words_h[:10]).rstrip(",")
                if hook_line and hook_line[0].islower():
                    hook_line = hook_line[0].upper() + hook_line[1:]
                overlays_track.insert(0, {
                    "id": "ov-auto-hook-card",
                    "type": "hook_banner",
                    "lines": [hook_line],
                    "theme": "white",
                    "font_size": 60,
                    "start": 0.0,
                    "end": hook_end,
                })

    # Auto-generate luxury serif sbv_card (Amazon SBV) or animated_title (Cut Video) if no explicit overlays were authored
    if (is_sbv or is_cut_video) and not overlays_track and edited_duration >= 1.5:
        source_beats = beats if beats else [
            {"type": "HOOK" if i == 0 else ("CTA" if i == len(captions) - 1 else "DEMO"),
             "text": c["text"], "start": c["start"], "end": c["end"]}
            for i, c in enumerate(captions[::max(1, len(captions) // 4)])
        ]
        for b_i, b in enumerate(source_beats):
            if is_cut_video and b.get("type") not in ("HOOK", "DEMO", "CTA") and b_i > 0:
                continue
            txt = str(b.get("text") or "").strip()
            if not txt:
                continue
            words_b = txt.split()
            if is_sbv:
                # Amazon SBV rule: max 7 words per card, held >= 2.5s, editorial serif in left/upper_left third
                short_txt = " ".join(words_b[:7])
                clauses = [c.strip() for c in re.split(r"(?<=[.!?])\s+", short_txt) if c.strip()]
                sections = clauses[:2] if len(clauses) >= 2 else [short_txt]
                pos = "upper_left" if (b_i % 2 == 1) else "left"
                overlays_track.append({
                    "id": f"ov-sbv-{len(overlays_track) + 1}",
                    "type": "sbv_card",
                    "sections": sections,
                    "position": pos,
                    "theme": "auto",
                    "scrim": True,
                    "rule": True,
                    "animate": "sbv_fade",
                    "start": round(float(b["start"]), 3),
                    "end": round(min(edited_duration, max(float(b["start"]) + 2.5, float(b["end"]))), 3),
                })
            else:
                headline = " ".join(words_b[:6])
                sub_line = " ".join(words_b[6:13]) if len(words_b) > 6 else ""
                overlays_track.append({
                    "id": f"ov-auto-{len(overlays_track) + 1}",
                    "type": "animated_title",
                    "title": headline,
                    "sub_text": sub_line,
                    "position": "center" if b.get("type") == "HOOK" else "lower_left",
                    "style": "clean" if b.get("type") == "HOOK" else "badge",
                    "accent": brand_accent,
                    "animate": brand_profile["text_animate"],
                    "start": round(float(b["start"]), 3),
                    "end": round(min(edited_duration, max(float(b["start"]) + 1.4, float(b["end"]))), 3),
                })

    # Prevent overlapping headers or media_cards when two consecutive beats clamp to the same timestamp
    header_types = {"editorial_hook", "step_header", "formula_row", "hook_banner", "pill_stack", "animated_title", "sbv_card"}
    for group_types in (header_types, {"media_cards"}):
        group = [o for o in overlays_track if o.get("type") in group_types]
        group.sort(key=lambda o: (o["start"], o["end"]))
        for i in range(len(group) - 1):
            cur_o, nxt_o = group[i], group[i + 1]
            if cur_o["end"] > nxt_o["start"]:
                if nxt_o["start"] - cur_o["start"] >= 0.35:
                    cur_o["end"] = round(nxt_o["start"] - 0.02, 3)
                else:
                    # Split shared window cleanly in half
                    mid = round((cur_o["start"] + max(cur_o["end"], nxt_o["end"])) / 2.0, 3)
                    cur_o["end"] = max(cur_o["start"] + 0.2, mid - 0.01)
                    nxt_o["start"] = mid
                    nxt_o["end"] = max(nxt_o["start"] + 0.2, nxt_o["end"])

    # 3. Script-directed SFX cues (completely omitted in muted Amazon SBV mode)
    sfx_track: list[dict] = []
    if sfx_pool and edited_duration > 0.5 and not mute_audio:
        explicit_sfx_times: list[float] = []
        for beat in beats:
            sfx_q = beat.get("directives", {}).get("sfx_query", "")
            if sfx_q:
                kw = re.findall(r"[a-z0-9]+", sfx_q.lower())
                picked = _pick_sfx(sfx_pool, kw, len(sfx_track))
                if picked:
                    t_cue = round(max(0.0, beat["start"]), 3)
                    sfx_track.append({
                        "id": f"sfx-{len(sfx_track) + 1}",
                        "asset_id": picked["id"],
                        "name": picked["name"],
                        "path": picked["path"],
                        "time": t_cue,
                        "volume": 0.42 if is_organic else 0.56,
                        "reason": f"[{beat['type']}] Script SFX: {sfx_q}",
                    })
                    explicit_sfx_times.append(t_cue)

        # In organic_ugc & explainer_ugc mode, skip automatic synthetic hook thumps, whooshes, and cash chimes for natural audio
        if not is_clean_style:
            # Hook opener if no explicit SFX near start
            if not any(t < 0.6 for t in explicit_sfx_times):
                hook_sfx = _pick_sfx(sfx_pool, ["pop", "riser", "thump", "bass"], 0)
                if hook_sfx:
                    sfx_track.append({
                        "id": f"sfx-{len(sfx_track) + 1}",
                        "asset_id": hook_sfx["id"],
                        "name": hook_sfx["name"],
                        "path": hook_sfx["path"],
                        "time": 0.05,
                        "volume": 0.52,
                        "reason": "Hook opener",
                    })

            # Whoosh on B-roll cut-ins (skip if explicit SFX already placed nearby)
            for b in broll_track:
                if any(abs(t - b["start"]) < 0.45 for t in explicit_sfx_times):
                    continue
                whoosh_sfx = _pick_sfx(sfx_pool, ["whoosh", "swoosh", "slide", "swish"], len(sfx_track))
                if whoosh_sfx:
                    sfx_track.append({
                        "id": f"sfx-{len(sfx_track) + 1}",
                        "asset_id": whoosh_sfx["id"],
                        "name": whoosh_sfx["name"],
                        "path": whoosh_sfx["path"],
                        "time": round(max(0.0, b["start"] - 0.12), 3),
                        "volume": 0.48,
                        "reason": f"B-roll transition ({b['name']})",
                    })

            # CTA chime on CTA beat (or near end)
            cta_beat = next((b for b in beats if b["type"] == "CTA"), None)
            cta_time = cta_beat["start"] if cta_beat else max(1.0, edited_duration - 1.8)
            if edited_duration > 2.5 and not any(abs(t - cta_time) < 0.5 for t in explicit_sfx_times):
                cta_sfx = _pick_sfx(sfx_pool, ["ding", "cash", "chime", "bell", "pop"], 2)
                if cta_sfx:
                    sfx_track.append({
                        "id": f"sfx-{len(sfx_track) + 1}",
                        "asset_id": cta_sfx["id"],
                        "name": cta_sfx["name"],
                        "path": cta_sfx["path"],
                        "time": round(cta_time, 3),
                        "volume": 0.48,
                        "reason": "CTA highlight",
                    })

    # 4. BGM selection (honors [BGM: query] directive; completely off in muted Amazon SBV, muted by default in organic_ugc)
    bgm_config = project.get("bgm") or {}
    bgm_query = next((b.get("global_bgm_query") for b in beats if b.get("global_bgm_query")), "")
    has_uploaded_music = bool(project.get("uploaded_music"))
    default_bgm_vol = 0.12 if is_explainer else (0.10 if is_organic else (0.22 if is_cut_video else 0.24))
    default_duck = 0.72 if is_explainer else (0.75 if is_organic else 0.65)

    if mute_audio or (bgm_query and bgm_query.lower() in ("none", "off", "mute")):
        bgm_config = {"enabled": False, "name": "", "path": "", "volume": 0.0, "ducking": True}
    elif bgm_query and music_pool:
        q_tokens = re.findall(r"[a-z0-9]+", bgm_query.lower())
        preferred = max(
            music_pool,
            key=lambda m: sum(3 for qt in q_tokens if qt in m["name"].lower()),
        )
        bgm_config = {
            "enabled": True,
            "asset_id": preferred["id"],
            "name": preferred["name"],
            "path": preferred["path"],
            "volume": default_bgm_vol,
            "ducking": True,
            "duck_amount": default_duck,
        }
    elif is_organic and not has_uploaded_music and not bgm_config.get("path"):
        bgm_config = {"enabled": False, "name": "", "path": "", "volume": 0.0, "ducking": True}
    elif not bgm_config.get("path") and music_pool:
        pref_keys = ("chill", "lofi", "ambient", "soft", "easy") if is_explainer else ("upbeat", "ecom", "easy", "pop", "chill")
        preferred = next(
            (m for m in music_pool if any(k in m["name"].lower() for k in pref_keys)),
            music_pool[0],
        )
        bgm_config = {
            "enabled": True,
            "asset_id": preferred["id"],
            "name": preferred["name"],
            "path": preferred["path"],
            "volume": default_bgm_vol,
            "ducking": True,
            "duck_amount": default_duck,
        }

    zoom_track = _build_emphasis_zoom_track(beats, captions, broll_track, edited_duration, mode)

    return {
        "brand_style": req_brand,
        "beats": beats,
        "broll_track": broll_track,
        "zoom_track": zoom_track,
        "transitions_track": transitions_track,
        "overlays_track": overlays_track,
        "sfx_track": sfx_track,
        "bgm": bgm_config,
    }
