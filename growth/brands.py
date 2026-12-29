"""Reads brands/*.toml, checks them, and copies them to Baserow."""
import re
import tomllib

from .config import ROOT, Problem

# Platforms that work with text alone or with a picture added later in Postiz.
# The number is the longest caption we allow.
PLATFORMS = {
    "instagram": 2200, "instagram-standalone": 2200, "facebook": 5000, "linkedin": 3000, "linkedin-page": 3000,
    "threads": 500, "x": 280, "bluesky": 300, "mastodon": 500, "youtube": 5000, "tiktok": 2200,
}
SOURCES = {"reddit", "hackernews", "github", "youtube", "x"}
KEYS = {"slug", "name", "audience", "offer", "tone", "language", "postiz_group", "active", "facts",
        "banned_claims", "channels", "research", "look", "sound", "sales"}
LOOK = {"background": "#101418", "text": "#FFFFFF", "accent": "#FFB020", "font": "Inter"}
MUSIC = ("calm", "bright", "steady", "none")
# The voices that speak each language. The first one is used when the brand file names none.
VOICES = {"english": ("af_heart", "af_nova", "af_sky", "am_adam", "am_michael", "bf_emma", "bf_isabella", "bm_george"),
          "spanish": ("ef_dora",), "french": ("ff_siwis",), "hindi": ("hf_alpha",), "italian": ("if_sara",), "portuguese": ("pf_dora",)}
SALES = {"sender_name", "sender_role", "sender_email", "email_provider", "website", "booking_url", "pricing", "benefits",
         "postal_address", "industries", "titles", "places", "company_size", "max_emails_a_day", "warmup_started",
         "do_not_contact", "claude_or_codex"}


def load(folder=None):
    folder = folder or ROOT / "brands"
    brands, problems = [], []
    for path in sorted(folder.glob("*.toml")):
        try:
            brand = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as error:
            problems.append(f"{path.name}: {error}")
            continue
        problems += [f"{path.name}: {p}" for p in check(brand, path.stem)]
        brands.append(brand)
    used = {}
    for brand in brands:
        for channel in brand.get("channels", []):
            cid = channel.get("postiz_channel_id")
            if cid and used.setdefault(cid, brand.get("slug")) != brand.get("slug"):
                problems.append(f"Postiz channel {cid} is used by both {used[cid]} and {brand.get('slug')}")
    if problems:
        raise Problem("Please fix these brand files:\n  - " + "\n  - ".join(problems))
    if not brands:
        raise Problem("There are no brand files in the brands folder.")
    return brands


def check(brand, file_name):
    problems = [f'"{k}" is not a known setting' for k in brand.keys() - KEYS]
    for key in ("slug", "name", "audience", "offer", "tone", "postiz_group"):
        if not isinstance(brand.get(key), str) or not brand[key].strip():
            problems.append(f'"{key}" is missing')
    if brand.get("slug") != file_name or not re.fullmatch(r"[a-z0-9-]+", file_name):
        problems.append("the slug must match the file name and use only a-z, 0-9 and -")
    for key in ("facts", "banned_claims"):
        if not all(isinstance(v, str) and v.strip() for v in brand.get(key, [])):
            problems.append(f'"{key}" must be a list of texts')
    seen = set()
    for channel in brand.get("channels", []):
        platform = channel.get("platform")
        if platform not in PLATFORMS:
            problems.append(f'platform "{platform}" is not supported yet. Use one of: {", ".join(PLATFORMS)}')
        if platform in seen:
            problems.append(f"{platform} is listed twice")
        seen.add(platform)
    research = brand.get("research", {})
    if set(research.get("sources", [])) - SOURCES:
        problems.append(f"research sources must be from: {', '.join(sorted(SOURCES))}")
    if len(research.get("searches", [])) > 5:
        problems.append("use at most 5 research searches")
    look = brand.get("look", {})
    for key, value in look.items():
        if key not in LOOK:
            problems.append(f'"{key}" is not a known [look] setting')
        elif not re.fullmatch(r"[A-Za-z0-9 ]{2,40}" if key == "font" else r"#[0-9A-Fa-f]{6}", str(value)):
            problems.append(f'[look] {key} must be ' + ("a font name" if key == "font" else "a colour like #1A2B3C"))
    sound = brand.get("sound", {})
    problems += [f'"{k}" is not a known [sound] setting' for k in sound.keys() - {"voice", "music", "effects"}]
    speaks = VOICES.get(brand.get("language", "English").lower(), ())
    if sound.get("voice", "none") not in (*speaks, "none"):
        problems.append(f"[sound] voice must be one of: {', '.join((*speaks, 'none'))}")
    music = sound.get("music", "calm")
    if music not in MUSIC:
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.(mp3|wav|m4a)", str(music)):
            problems.append(f"[sound] music must be one of {', '.join(MUSIC)}, or a file in the music folder such as my-track.mp3")
        elif not (ROOT / "music" / music).exists():
            problems.append(f"[sound] music: there is no file music/{music}")
    if not isinstance(sound.get("effects", True), bool):
        problems.append("[sound] effects must be true or false")
    problems += [f'"{k}" is not a known [sales] setting' for k in brand.get("sales", {}).keys() - SALES]
    return problems


def sync(rows, brands):
    """Files win over Baserow for brands and channels. Removed ones are switched off, never deleted."""
    known = {r["Slug"]: r for r in rows.list("brands")}
    channels = {r["Key"]: r for r in rows.list("channels")}
    keep_brands, keep_channels = set(), set()
    for brand in brands:
        values = {
            "Slug": brand["slug"], "Name": brand["name"], "Audience": brand["audience"], "Offer": brand["offer"],
            "Tone": brand["tone"], "Language": brand.get("language", "English"),
            "Facts": "\n".join(brand.get("facts", [])), "Banned claims": "\n".join(brand.get("banned_claims", [])),
            "Postiz group": brand["postiz_group"], "Active": brand.get("active", True)}
        row = rows.change("brands", known[brand["slug"]]["id"], values) if brand["slug"] in known \
            else rows.add("brands", values)
        keep_brands.add(brand["slug"])
        for channel in brand.get("channels", []):
            key = f"{brand['slug']}:{channel['platform']}"
            keep_channels.add(key)
            values = {"Key": key, "Brand": [row["id"]], "Platform": channel["platform"],
                      "Postiz channel ID": channel.get("postiz_channel_id", ""),
                      "Max length": channel.get("max_length", PLATFORMS[channel["platform"]]),
                      "Active": bool(channel.get("postiz_channel_id"))}
            rows.change("channels", channels[key]["id"], values) if key in channels else rows.add("channels", values)
    for table, existing, keep in (("brands", known, keep_brands), ("channels", channels, keep_channels)):
        for key, row in existing.items():
            if key not in keep and row["Active"]:
                rows.change(table, row["id"], {"Active": False})
    return len(keep_brands), len(keep_channels)
