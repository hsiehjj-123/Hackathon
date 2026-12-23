import os
import re
import tempfile
import threading
import time
from datetime import datetime, timezone
from functools import wraps
from uuid import uuid4

import requests
from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from sqlalchemy import inspect, or_, text
from sqlalchemy.exc import SQLAlchemyError

from ai import (
    DASHSCOPE_AVAILABLE,
    DASHSCOPE_MODEL,
    analyse_report,
    check_qwen,
    extract_voice_fields,
    transcribe_audio,
)
from models import (
    ElderlyProfile,
    Organisation,
    Report,
    ReportNote,
    db,
    utcnow,
)
from seed import seed_demo_data

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "eldercare-local-dev-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///eldercare.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
os.makedirs(app.instance_path, exist_ok=True)
VOICE_NOTES_DIR = os.path.join(app.instance_path, "voice_notes")
os.makedirs(VOICE_NOTES_DIR, exist_ok=True)
MAX_AUDIO_BYTES = 10 * 1024 * 1024
db.init_app(app)

ACTIVE_STATUSES = ("Assigned",)
OPEN_STATUSES = ("Pending Review", "Assigned")
VALID_STATUSES = ("Pending Review", "Assigned", "Resolved")
STATUS_BADGES = {
    "Pending Review": "text-bg-secondary",
    "Assigned": "text-bg-primary",
    "Resolved": "text-bg-success",
}
ORGANISATION_NAMES = (
    "Organisation 1",
    "Organisation 2",
    "Organisation 3",
    "Organisation 4",
)

VOICE_MIME_EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/aac": "aac",
    "audio/flac": "flac",
    "audio/amr": "amr",
    "audio/opus": "opus",
}

ALLOWED_AUDIO_EXTENSIONS = {
    "webm", "ogg", "wav", "mp3", "m4a", "mp4", "aac", "flac", "amr", "opus",
}

VOICE_EXTENSION_MIMES = {
    "webm": "audio/webm",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "mp4": "audio/mp4",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "amr": "audio/amr",
    "opus": "audio/ogg",
}


def voice_upload_extension(upload):
    mime = (upload.mimetype or "").split(";")[0].strip().lower()
    extension = VOICE_MIME_EXTENSIONS.get(mime, "")
    if not extension:
        extension = os.path.splitext(upload.filename)[1].lower().lstrip(".")
    return extension


def remove_voice_note_file(filename):
    if not filename:
        return
    try:
        os.remove(os.path.join(VOICE_NOTES_DIR, os.path.basename(filename)))
    except OSError:
        pass


def save_voice_note(upload):
    extension = voice_upload_extension(upload)
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        raise ValueError("Unsupported audio format. Record with Chrome, Edge or Firefox.")
    filename = f"{uuid4().hex}.{extension}"
    path = os.path.join(VOICE_NOTES_DIR, filename)
    try:
        upload.save(path)
        if os.path.getsize(path) > MAX_AUDIO_BYTES:
            raise ValueError("Recording is too large. Keep it under 10 MB.")
    except Exception:
        remove_voice_note_file(filename)
        raise
    return filename, VOICE_EXTENSION_MIMES.get(extension, "application/octet-stream")


def api_key():
    return os.getenv("DASHSCOPE_API_KEY", "").strip()


def ai_configured():
    return bool(api_key()) and DASHSCOPE_AVAILABLE


_ai_test_lock = threading.Lock()
_ai_test_state = {
    "ok": False,
    "mode": "unknown",
    "message": "AI connection has not been tested yet.",
    "checked_at": "",
}


def run_ai_connection_test():
    key = api_key()
    if not key:
        ok = False
        mode = "demo"
        message = "No DASHSCOPE_API_KEY configured - the app is running in demo mode with local heuristics."
    else:
        ok, message = check_qwen(key)
        mode = "qwen" if ok else "error"
    state = {
        "ok": ok,
        "mode": mode,
        "message": message,
        "checked_at": datetime.now().strftime("%d %b %Y, %H:%M:%S"),
    }
    with _ai_test_lock:
        _ai_test_state.update(state)
    return state


def get_ai_test_state():
    with _ai_test_lock:
        return dict(_ai_test_state)


def ai_test_line(state):
    message = (state.get("message") or "").strip().rstrip(".")
    if not state.get("checked_at"):
        return message
    return f"{message}. Last checked: {state['checked_at']}" if message else ""


def current_mode():
    return "user" if session.get("mode") == "user" else "admin"


def current_organisation():
    organisation_id = session.get("admin_org_id")
    if not organisation_id:
        return None
    return db.session.get(Organisation, organisation_id)


def admin_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_mode() != "admin":
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Switch to admin mode to use this feature."}), 403
            return redirect(url_for("user_home"))
        if current_organisation() is None:
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Log in as an organisation to use this feature."}), 401
            next_path = request.full_path.rstrip("?")
            return redirect(url_for("admin_login", next=next_path))
        return view(*args, **kwargs)

    return wrapped


def user_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_mode() != "user":
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped


EMERGENCY_PATTERN = re.compile(
    r"\b(shout(?:s|ing)?|scream(?:s|ing)?|cry(?:ing)?\s+for\s+help|help"
    r"|decompos\w*|strong\s+(?:smell|odor)|stench|unconscious|not\s+breathing"
    r"|no\s+pulse|bleed(?:ing)?|chest\s+pain|collaps\w*|fell|fallen|fall"
    r"|injur\w*|abuse|emergency)\b",
    re.IGNORECASE,
)


def is_emergency(score, concerns, report_text):
    if score is not None and score >= 7:
        return True
    haystack = " ".join([*(concerns or []), report_text or ""])
    return bool(EMERGENCY_PATTERN.search(haystack))


def format_incident(value):
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%d %b %Y, %H:%M")
    except ValueError:
        return value


UNKNOWN_VALUES = {"", "unknown", "none", "nil", "n/a", "na", "-"}


def is_unknown(value):
    return (value or "").strip().lower() in UNKNOWN_VALUES


POSTAL_LOOKUP_TIMEOUT = (2, 4)
POSTAL_LOOKUP_USER_AGENT = "Elderconnect/1.0 (welfare-report triage)"
ONE_MAP_TOKEN_URL = "https://www.onemap.gov.sg/api/auth/post/getToken"
ONE_MAP_SEARCH_URL = "https://www.onemap.gov.sg/api/common/elastic/search"
PHOTON_SEARCH_URL = "https://photon.komoot.io/api/"
STREET_ABBREVIATIONS = {
    "ave": "avenue",
    "av": "avenue",
    "st": "street",
    "rd": "road",
    "cres": "crescent",
    "dr": "drive",
    "lor": "lorong",
    "cl": "close",
    "ter": "terrace",
    "pl": "place",
    "pk": "park",
    "sq": "square",
    "hts": "heights",
    "bt": "bukit",
    "kg": "kampong",
    "jln": "jalan",
    "upp": "upper",
    "nth": "north",
    "sth": "south",
}
_one_map_cache = {"token": "", "expires_at": 0.0}


def normalise_key(value):
    key = re.sub(r"[^a-z0-9]+", " ", ("" if value is None else str(value)).lower())
    key = re.sub(r"\bblk\b", "block", key)
    return re.sub(r"\s+", " ", key).strip()


def extract_postal_code(value):
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", value or "")
    return match.group(1) if match else ""


def unit_match_key(value):
    text_value = value or ""
    match = re.search(
        r"#\s*(\d{1,3})\s*-\s*(\d{1,4})\s*([A-Za-z]?)(?![A-Za-z0-9])", text_value
    )
    if not match:
        match = re.search(
            r"(?<![\d-])(\d{1,3})\s*-\s*(\d{1,4})([A-Za-z]?)(?![\dA-Za-z-])",
            text_value,
        )
    if not match:
        return ""
    level, unit, suffix = match.groups()
    return f"{int(level):02d}-{int(unit)}{suffix.lower()}"


def postal_unit_key(value):
    postal_code = extract_postal_code(value)
    unit_key = unit_match_key(value)
    if not (postal_code and unit_key):
        return ""
    return f"{postal_code}|{unit_key}"


def address_match_key(value):
    # Secondary key: block + street + unit. Postal codes are excluded so older
    # profiles without a postal code still match reports that include one.
    without_postal = re.sub(r"\bsingapore\s*\d{6}\b", " ", value or "", flags=re.I)
    without_postal = re.sub(r"(?<!\d)\d{6}(?!\d)", " ", without_postal)
    return normalise_key(without_postal)


def address_match_keys(value):
    keys = [address_match_key(value), normalise_key(value)]
    return [key for index, key in enumerate(keys) if key and key not in keys[:index]]


def normalise_block_number(value):
    text_value = "" if value is None else str(value)
    return re.sub(r"[^a-z0-9]+", "", text_value.lower())


def normalise_street_name(value):
    return " ".join(
        STREET_ABBREVIATIONS.get(word, word) for word in normalise_key(value).split()
    )


def street_names_match(left, right):
    left_key = normalise_street_name(left)
    right_key = normalise_street_name(right)
    if not (left_key and right_key):
        return False
    if left_key == right_key:
        return True
    # OSM and OneMap sometimes reverse road names, e.g. "Lorong 4 Toa Payoh".
    return sorted(left_key.split()) == sorted(right_key.split())


def _one_map_token():
    token = os.getenv("ONEMAP_TOKEN", "").strip()
    if token:
        return token
    now = time.time()
    if _one_map_cache["token"] and _one_map_cache["expires_at"] > now + 60:
        return _one_map_cache["token"]
    email = os.getenv("ONEMAP_EMAIL", "").strip()
    password = os.getenv("ONEMAP_PASSWORD", "")
    if not (email and password):
        return ""
    try:
        response = requests.post(
            ONE_MAP_TOKEN_URL,
            json={"email": email, "password": password},
            timeout=POSTAL_LOOKUP_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError, TypeError):
        return ""
    token = str(payload.get("access_token") or "").strip()
    if not token:
        return ""
    try:
        expires_at = float(payload.get("expiry_timestamp") or 0)
    except (TypeError, ValueError):
        expires_at = 0.0
    if expires_at > 1e11:
        expires_at /= 1000
    if expires_at <= now:
        expires_at = now + 3600
    _one_map_cache["token"] = token
    _one_map_cache["expires_at"] = expires_at
    return token


def _lookup_postal_one_map(block_number, street_name):
    block_key = normalise_block_number(block_number)
    for attempt in range(2):
        token = _one_map_token()
        if not token:
            return ""
        try:
            response = requests.get(
                ONE_MAP_SEARCH_URL,
                params={
                    "searchVal": f"Blk {block_number} {street_name}",
                    "returnGeom": "N",
                    "getAddrDetails": "Y",
                    "pageNum": 1,
                },
                headers={"Authorization": f"Bearer {token}"},
                timeout=POSTAL_LOOKUP_TIMEOUT,
            )
        except requests.RequestException:
            return ""
        if attempt == 0 and response.status_code in (401, 403):
            # Cached email/password tokens expire after a few days; refresh once.
            if not os.getenv("ONEMAP_TOKEN", "").strip():
                _one_map_cache.update(token="", expires_at=0.0)
                continue
            return ""
        try:
            response.raise_for_status()
            results = response.json().get("results") or []
        except (requests.RequestException, ValueError, AttributeError):
            return ""
        for result in results:
            if normalise_block_number(result.get("BLK_NO")) != block_key:
                continue
            if not street_names_match(result.get("ROAD_NAME"), street_name):
                continue
            postal_code = extract_postal_code(
                str(result.get("POSTAL") or result.get("ADDRESS") or "")
            )
            if postal_code:
                return postal_code
        return ""
    return ""


def _lookup_postal_photon(block_number, street_name):
    block_key = normalise_block_number(block_number)
    try:
        response = requests.get(
            PHOTON_SEARCH_URL,
            params={
                "q": f"Blk {block_number} {street_name} Singapore",
                "limit": 10,
                "lang": "en",
            },
            headers={"User-Agent": POSTAL_LOOKUP_USER_AGENT},
            timeout=POSTAL_LOOKUP_TIMEOUT,
        )
        response.raise_for_status()
        features = response.json().get("features") or []
    except (requests.RequestException, ValueError, AttributeError):
        return ""
    for feature in features:
        properties = feature.get("properties") or {}
        country = str(properties.get("countrycode") or "").upper()
        if country and country != "SG":
            continue
        if normalise_block_number(properties.get("housenumber")) != block_key:
            continue
        if not street_names_match(properties.get("street"), street_name):
            continue
        postal_code = extract_postal_code(str(properties.get("postcode") or ""))
        if postal_code:
            return postal_code
    return ""


def lookup_postal_code(block_number, street_name):
    if not (
        normalise_block_number(block_number)
        and normalise_street_name(street_name)
    ):
        return ""
    postal_code = _lookup_postal_one_map(block_number, street_name)
    if postal_code:
        return postal_code
    return _lookup_postal_photon(block_number, street_name)


def find_profile_by_address(address):
    primary_key = postal_unit_key(address)
    if primary_key:
        profile = ElderlyProfile.query.filter(
            ElderlyProfile.postal_unit_key == primary_key
        ).first()
        if profile:
            return profile
    keys = address_match_keys(address)
    if not keys:
        return None
    return ElderlyProfile.query.filter(ElderlyProfile.address_key.in_(keys)).first()


def compose_address(block_number, street_name, unit_number, postal_code):
    address = f"Blk {block_number} {street_name} #{unit_number}"
    if postal_code:
        address += f" Singapore {postal_code}"
    return address


def parse_address_text(address):
    match = re.match(
        r"^\s*(?:blk|block)\.?\s*([A-Za-z0-9]+)\s+(.+?)\s*#\s*"
        r"(\d{1,3}\s*-\s*\d{1,4}[A-Za-z]?)"
        r"(?:\s*,?\s*singapore(?:\s+(\d{6}))?)?\s*$",
        (address or "").strip(),
        flags=re.I,
    )
    if not match:
        return None
    block_number, street_name, unit_number, postal_code = match.groups()
    street_name = re.sub(r"\s+", " ", street_name.strip().rstrip(",")).strip()
    unit_number = re.sub(r"\s*-\s*", "-", unit_number)
    return block_number, street_name, unit_number, postal_code or ""


def with_auto_postal(address):
    if extract_postal_code(address):
        return address
    parts = parse_address_text(address)
    if not parts:
        return address
    block_number, street_name, unit_number, _postal_code = parts
    postal_code = lookup_postal_code(block_number, street_name)
    if not postal_code:
        return address
    return compose_address(block_number, street_name, unit_number, postal_code)


def parse_address_form(form):
    block_number = re.sub(
        r"^(?:blk|block)\.?\s*",
        "",
        (form.get("block_number") or "").strip(),
        flags=re.I,
    )
    block_number = re.sub(r"\s+", "", block_number)[:12]
    street_name = re.sub(r"\s+", " ", (form.get("street_name") or "").strip())[:120]
    unit_number = re.sub(r"^#\s*", "", (form.get("unit_number") or "").strip())
    unit_number = re.sub(r"\s+", "", unit_number)[:12]
    postal_code = re.sub(r"\s+", "", (form.get("postal_code") or "").strip())
    return block_number, street_name, unit_number, postal_code


def address_form_error(block_number, street_name, unit_number, postal_code):
    if not (block_number and street_name and unit_number):
        return "Blk number, street name and unit number are required."
    if not re.fullmatch(r"[A-Za-z0-9]{1,10}", block_number):
        return "Enter a valid block number, for example 12 or 12A."
    if not re.fullmatch(r"\d{1,3}-\d{1,4}[A-Za-z]?", unit_number):
        return "Enter the unit number as level-unit, for example 04-21."
    if postal_code and not re.fullmatch(r"\d{6}", postal_code):
        return "Enter a 6-digit Singapore postal code, or leave it blank."
    return ""


def find_matching_profile(name, address):
    if not is_unknown(address):
        profile = find_profile_by_address(address)
        if profile:
            return profile
    if not is_unknown(name):
        profile = ElderlyProfile.query.filter_by(
            name_key=normalise_key(name)
        ).first()
        if profile and (is_unknown(address) or is_unknown(profile.address)):
            return profile
    return None


def merge_concerns(existing, incoming):
    merged = list(existing or [])
    seen = {item.strip().lower() for item in merged if item}
    for concern in incoming or []:
        label = (concern or "").strip()
        if label and label.lower() not in seen:
            merged.append(label)
            seen.add(label.lower())
    return merged


def update_profile_from_report(
    profile, name, address, concerns, observation, name_en="", address_en=""
):
    if not is_unknown(name) and is_unknown(profile.name):
        profile.name = name
        profile.name_key = normalise_key(name)
    if not is_unknown(name_en) and is_unknown(profile.name_en):
        profile.name_en = name_en
    if not is_unknown(address) and is_unknown(profile.address):
        profile.address = address
        profile.address_key = address_match_key(address)
    if not profile.postal_unit_key and not is_unknown(address):
        profile.postal_unit_key = postal_unit_key(address) or None
    if not is_unknown(address_en) and is_unknown(profile.address_en):
        profile.address_en = address_en
    profile.concerns = merge_concerns(profile.concerns, concerns)
    if not (profile.situation or "").strip() and (observation or "").strip():
        profile.situation = observation.strip()
    profile.updated_at = utcnow()


def ensure_profile_for_report(
    name, address, concerns, observation, name_en="", address_en=""
):
    if is_unknown(name) and is_unknown(address):
        return None
    profile = find_matching_profile(name, address)
    if profile is None:
        profile = ElderlyProfile(
            name=name if not is_unknown(name) else "Unknown",
            name_en=name_en if not is_unknown(name_en) else None,
            address=address if not is_unknown(address) else "Unknown",
            address_en=address_en if not is_unknown(address_en) else None,
            address_key=address_match_key(address),
            postal_unit_key=postal_unit_key(address) or None,
            name_key=normalise_key(name),
            situation=(observation or "").strip(),
            concerns=merge_concerns([], concerns),
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.session.add(profile)
        db.session.flush()
    else:
        update_profile_from_report(
            profile, name, address, concerns, observation, name_en, address_en
        )
    return profile


def report_observation(report):
    raw_text = report.raw_text or ""
    marker = "\nObservation: "
    if marker in raw_text:
        return raw_text.split(marker, 1)[1].strip()
    return raw_text.strip()


def seed_organisations():
    organisations = {}
    for name in ORGANISATION_NAMES:
        organisation = Organisation.query.filter_by(name=name).first()
        if organisation is None:
            organisation = Organisation(name=name)
            db.session.add(organisation)
            db.session.flush()
        organisations[name] = organisation
    # Cases marked Assigned before organisations existed belong to Organisation 1.
    default_organisation = organisations["Organisation 1"]
    for report in Report.query.filter_by(status="Assigned").all():
        if not report.organisations:
            report.organisations = [default_organisation]
    db.session.commit()


def start_of_today_utc():
    local_midnight = datetime.now().astimezone().replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return local_midnight.astimezone(timezone.utc).replace(tzinfo=None)


def reports_submitted_today():
    return Report.query.filter(Report.created_at >= start_of_today_utc()).count()


def urgency_meta(score):
    if score is None:
        return {"label": "Unscored", "css": "", "badge": "bg-secondary"}
    if score >= 7:
        return {"label": "Urgent", "css": "card-urgent", "badge": "bg-danger"}
    if score >= 4:
        return {"label": "Needs follow-up", "css": "card-warning", "badge": "bg-warning text-dark"}
    return {"label": "Low priority", "css": "card-safe", "badge": "bg-success"}


def time_ago(value):
    if value is None:
        return ""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    seconds = int((utcnow() - value).total_seconds())
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min ago" if minutes == 1 else f"{minutes} mins ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hr ago" if hours == 1 else f"{hours} hrs ago"
    days = hours // 24
    if days == 1:
        return "yesterday"
    return f"{days} days ago"


app.jinja_env.filters["time_ago"] = time_ago
app.jinja_env.filters["format_incident"] = format_incident
app.jinja_env.globals["urgency_meta"] = urgency_meta


@app.context_processor
def inject_globals():
    return {
        "ai_configured": ai_configured(),
        "ai_model": DASHSCOPE_MODEL,
        "status_badges": STATUS_BADGES,
        "mode": current_mode(),
        "current_organisation": current_organisation(),
        "organisations": Organisation.query.order_by(Organisation.id).all(),
    }


@app.route("/user")
def user_home():
    return render_template("user_home.html")


@app.route("/user/report")
def report_form():
    return render_template("report_form.html")


@app.route("/user/register", methods=["GET", "POST"])
@user_only
def register_elderly():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()[:100]
        situation = (request.form.get("situation") or "").strip()[:3000]
        address_parts = parse_address_form(request.form)
        address_error = address_form_error(*address_parts)
        if address_error:
            return (
                render_template(
                    "register_elderly.html",
                    error=address_error,
                ),
                400,
            )
        address = compose_address(*address_parts)
        if not (name and situation):
            return (
                render_template(
                    "register_elderly.html",
                    error="Please provide the resident's name and current situation.",
                ),
                400,
            )
        if is_unknown(name) or is_unknown(address):
            return (
                render_template(
                    "register_elderly.html",
                    error="Please use the resident's real name and address.",
                ),
                400,
            )
        address = with_auto_postal(address)

        existing = find_profile_by_address(address)
        if existing:
            if is_unknown(existing.name):
                existing.name = name
                existing.name_key = normalise_key(name)
            if is_unknown(existing.address):
                existing.address = address
                existing.address_key = address_match_key(address)
            if not existing.postal_unit_key:
                existing.postal_unit_key = postal_unit_key(address) or None
            current = (existing.situation or "").strip()
            if situation.lower() not in current.lower():
                existing.situation = f"{current}\n\n{situation}".strip()
            existing.updated_at = utcnow()
            db.session.commit()
            return redirect(url_for("register_elderly", updated=existing.id))

        profile = ElderlyProfile(
            name=name,
            address=address,
            address_key=address_match_key(address),
            postal_unit_key=postal_unit_key(address) or None,
            name_key=normalise_key(name),
            situation=situation,
            concerns=[],
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.session.add(profile)
        db.session.commit()
        return redirect(url_for("register_elderly", created=profile.id))

    created_profile = None
    updated_profile = None
    created_id = request.args.get("created", type=int)
    updated_id = request.args.get("updated", type=int)
    if created_id:
        created_profile = db.session.get(ElderlyProfile, created_id)
    if updated_id:
        updated_profile = db.session.get(ElderlyProfile, updated_id)
    return render_template(
        "register_elderly.html",
        created_profile=created_profile,
        updated_profile=updated_profile,
    )


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    organisations = Organisation.query.order_by(Organisation.id).all()
    next_url = request.values.get("next", "")
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = ""
    if request.method == "POST":
        organisation_id = request.form.get("organisation_id", type=int) or 0
        organisation = db.session.get(Organisation, organisation_id)
        if organisation is None:
            return (
                render_template(
                    "admin_login.html",
                    organisations=organisations,
                    next_url=next_url,
                    error="Choose one of the organisation accounts to continue.",
                ),
                400,
            )
        session["mode"] = "admin"
        session["admin_org_id"] = organisation.id
        return redirect(next_url or url_for("index"))
    return render_template(
        "admin_login.html", organisations=organisations, next_url=next_url
    )


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("admin_org_id", None)
    session["mode"] = "admin"
    return redirect(url_for("admin_login"))


@app.route("/mode", methods=["POST"])
def set_mode():
    mode = (request.form.get("mode") or "").strip()
    if mode == "user":
        session["mode"] = "user"
        return redirect(url_for("user_home"))
    if mode == "admin":
        session["mode"] = "admin"
        if current_organisation() is None:
            return redirect(url_for("admin_login"))
        return redirect(url_for("index"))
    return redirect(
        url_for("user_home") if current_mode() == "user" else url_for("index")
    )


@app.route("/")
@admin_only
def index():
    active = Report.status.in_(OPEN_STATUSES)
    stats = {
        "very_urgent": Report.query.filter(active, Report.urgency_score >= 7).count(),
        "follow_up": Report.query.filter(active, Report.urgency_score.between(4, 6)).count(),
        "resolved": Report.query.filter_by(status="Resolved").count(),
        "submitted_today": reports_submitted_today(),
    }
    reports = (
        Report.query.filter_by(status="Pending Review")
        .order_by(Report.created_at.desc())
        .all()
    )
    organisation_counts = []
    for organisation in Organisation.query.order_by(Organisation.id).all():
        assigned = organisation.reports
        organisation_counts.append(
            {
                "organisation": organisation,
                "active": sum(1 for item in assigned if item.status in ACTIVE_STATUSES),
                "total": len(assigned),
            }
        )
    return render_template(
        "index.html",
        stats=stats,
        reports=reports,
        organisation_counts=organisation_counts,
    )


@app.route("/reports")
@admin_only
def reports():
    filter_name = request.args.get("filter", "all")
    search_query = (request.args.get("q") or "").strip()
    query = Report.query
    if filter_name == "pending":
        query = query.filter_by(status="Pending Review")
    elif filter_name == "critical":
        query = query.filter(Report.urgency_score >= 7)
    elif filter_name == "urgent":
        query = query.filter(Report.urgency_score.between(4, 6))
    elif filter_name == "low":
        query = query.filter(Report.urgency_score < 4)
    elif filter_name == "active":
        query = query.filter(Report.status.in_(ACTIVE_STATUSES))
    elif filter_name == "resolved":
        query = query.filter_by(status="Resolved")
    else:
        filter_name = "all"

    if search_query:
        term = (
            search_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like = f"%{term}%"
        query = query.filter(
            or_(
                Report.reporter_name.ilike(like, escape="\\"),
                Report.resident_name.ilike(like, escape="\\"),
                Report.resident_name_en.ilike(like, escape="\\"),
                Report.address.ilike(like, escape="\\"),
                Report.address_en.ilike(like, escape="\\"),
            )
        )

    counts = {
        "all": Report.query.count(),
        "pending": Report.query.filter_by(status="Pending Review").count(),
        "critical": Report.query.filter(Report.urgency_score >= 7).count(),
        "urgent": Report.query.filter(Report.urgency_score.between(4, 6)).count(),
        "low": Report.query.filter(Report.urgency_score < 4).count(),
        "active": Report.query.filter(Report.status.in_(ACTIVE_STATUSES)).count(),
        "resolved": Report.query.filter_by(status="Resolved").count(),
    }
    items = query.order_by(Report.created_at.desc()).all()
    return render_template(
        "reports.html",
        reports=items,
        counts=counts,
        current_filter=filter_name,
        search_query=search_query,
    )


@app.route("/reports/<int:report_id>")
@admin_only
def report_detail(report_id):
    report = db.get_or_404(Report, report_id)
    return render_template("report_detail.html", report=report)


@app.route("/reports/<int:report_id>/voice-note")
@admin_only
def report_voice_note(report_id):
    report = db.get_or_404(Report, report_id)
    filename = os.path.basename(report.voice_note_filename or "")
    if not filename:
        abort(404)
    path = os.path.join(VOICE_NOTES_DIR, filename)
    if not os.path.isfile(path):
        abort(404)
    return send_file(
        path,
        mimetype=report.voice_note_mime or "application/octet-stream",
        conditional=True,
    )


@app.route("/cases")
@admin_only
def cases():
    search_query = (request.args.get("q") or "").strip()
    selected_organisation = None
    organisation_id = request.args.get("organisation", type=int)
    query = Report.query.filter(Report.status.in_(ACTIVE_STATUSES))
    if organisation_id:
        selected_organisation = db.get_or_404(Organisation, organisation_id)
        query = query.filter(
            Report.organisations.any(Organisation.id == selected_organisation.id)
        )
    if search_query:
        term = (
            search_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like = f"%{term}%"
        query = query.filter(
            or_(
                Report.reporter_name.ilike(like, escape="\\"),
                Report.resident_name.ilike(like, escape="\\"),
                Report.resident_name_en.ilike(like, escape="\\"),
                Report.address.ilike(like, escape="\\"),
                Report.address_en.ilike(like, escape="\\"),
            )
        )
    items = query.order_by(
        Report.urgency_score.desc(), Report.created_at.desc()
    ).all()
    return render_template(
        "cases.html",
        reports=items,
        search_query=search_query,
        selected_organisation=selected_organisation,
    )


@app.route("/profiles")
@admin_only
def profiles():
    items = ElderlyProfile.query.order_by(ElderlyProfile.updated_at.desc()).all()
    return render_template("profiles.html", profiles=items)


@app.route("/profiles/<int:profile_id>")
@admin_only
def profile_detail(profile_id):
    profile = db.get_or_404(ElderlyProfile, profile_id)
    items = profile.reports.order_by(Report.created_at.desc()).all()
    return render_template("profile_detail.html", profile=profile, reports=items)


@app.route("/profiles/<int:profile_id>/delete", methods=["POST"])
@admin_only
def delete_profile(profile_id):
    profile = db.get_or_404(ElderlyProfile, profile_id)
    Report.query.filter_by(profile_id=profile.id).update({Report.profile_id: None})
    db.session.delete(profile)
    db.session.commit()
    return redirect(url_for("profiles", deleted=1))


@app.route("/settings")
@admin_only
def settings():
    ai_test = run_ai_connection_test()
    return render_template(
        "settings.html",
        db_backend=app.config["SQLALCHEMY_DATABASE_URI"].split(":", 1)[0],
        sdk_available=DASHSCOPE_AVAILABLE,
        dashscope_base_url=os.getenv("DASHSCOPE_BASE_URL", "").strip() or "SDK default (China mainland)",
        total_reports=Report.query.count(),
        active_cases=Report.query.filter(Report.status.in_(ACTIVE_STATUSES)).count(),
        ai_test=ai_test,
        ai_test_line=ai_test_line(ai_test),
    )


@app.route("/submit_report", methods=["POST"])
def submit_report():
    reporter = (request.form.get("reporter") or "").strip()[:100] or "Anonymous"
    resident = (request.form.get("resident_name") or "").strip()[:100]
    address_parts = None
    postal_code = ""
    if any(
        field in request.form
        for field in ("block_number", "street_name", "unit_number", "postal_code")
    ):
        address_parts = parse_address_form(request.form)
        address_error = address_form_error(*address_parts)
        if address_error:
            return jsonify({"error": address_error}), 400
        address = compose_address(*address_parts)
        postal_code = address_parts[3]
    else:
        address = (request.form.get("address") or "").strip()[:200]
        postal_code = extract_postal_code(address)
    incident = (request.form.get("incident_time") or "").strip()[:100]
    text = (request.form.get("report_text") or "").strip()
    if not (resident and address and incident and text):
        return (
            jsonify(
                {
                    "error": "Resident name, address, when it happened and observation are required."
                }
            ),
            400,
        )
    if len(text) > 5000:
        return jsonify({"error": "Observation must be 5,000 characters or fewer."}), 400
    if address_parts and not postal_code:
        postal_code = lookup_postal_code(address_parts[0], address_parts[1])
        address = compose_address(
            address_parts[0], address_parts[1], address_parts[2], postal_code
        )

    voice_upload = request.files.get("voice_note")
    voice_filename = None
    voice_mime = None
    if voice_upload and voice_upload.filename:
        try:
            voice_filename, voice_mime = save_voice_note(voice_upload)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    raw_text = (
        f"Resident: {resident}\n"
        f"Address: {address}\n"
        f"When it happened: {format_incident(incident)}\n"
        f"Observation: {text}"
    )
    details, mode = analyse_report(raw_text, api_key())
    details["resident_name"] = resident
    details["address"] = address
    details["postal_code"] = postal_code
    name_en = (details.get("resident_name_en") or "").strip()[:100]
    address_en = (details.get("address_en") or "").strip()[:200]
    if is_unknown(name_en):
        name_en = ""
    if is_unknown(address_en):
        address_en = ""
    emergency = is_emergency(details["urgency_score"], details["concerns"], text)
    try:
        report = Report(
            reporter_name=reporter,
            raw_text=raw_text,
            resident_name=resident,
            resident_name_en=name_en or None,
            address=address,
            address_en=address_en or None,
            incident_time=incident,
            concerns=details["concerns"],
            urgency_score=details["urgency_score"],
            ai_reasoning=details["ai_reasoning"],
            source_language=details.get("source_language"),
            translated_text=details.get("english_translation"),
            voice_note_filename=voice_filename,
            voice_note_mime=voice_mime,
            status="Pending Review",
            created_at=utcnow(),
        )
        db.session.add(report)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        remove_voice_note_file(voice_filename)
        return jsonify({"error": "The report could not be saved. Please try again."}), 500
    except Exception:
        db.session.rollback()
        remove_voice_note_file(voice_filename)
        raise

    return jsonify(
        {
            "success": True,
            "report_id": report.id,
            "profile_id": None,
            "mode": mode,
            "emergency": emergency,
            "data": details,
        }
    )


@app.route("/api/voice_note", methods=["POST"])
def voice_note():
    if not ai_configured():
        return (
            jsonify(
                {
                    "error": "Voice notes need Qwen. Add DASHSCOPE_API_KEY and restart the app."
                }
            ),
            503,
        )
    upload = request.files.get("audio")
    if upload is None or not upload.filename:
        return jsonify({"error": "No voice note was uploaded."}), 400

    extension = voice_upload_extension(upload)
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        return (
            jsonify(
                {
                    "error": "Unsupported audio format. Record with Chrome, Edge or Firefox."
                }
            ),
            415,
        )
    if request.content_length and request.content_length > app.config["MAX_CONTENT_LENGTH"]:
        return jsonify({"error": "Recording is too large. Keep it under 10 MB."}), 413

    handle, path = tempfile.mkstemp(suffix=f".{extension}", dir=app.instance_path)
    os.close(handle)
    try:
        upload.save(path)
        if os.path.getsize(path) > MAX_AUDIO_BYTES:
            return jsonify({"error": "Recording is too large. Keep it under 10 MB."}), 413

        speech = transcribe_audio(path, api_key())
        current_time = datetime.now().strftime("%Y-%m-%dT%H:%M")
        try:
            fields = extract_voice_fields(
                speech["transcript"], api_key(), current_time
            )
        except Exception:
            fields = {
                "resident_name": "",
                "block_number": "",
                "street_name": "",
                "unit_number": "",
                "postal_code": "",
                "incident_time": "",
                "observation": speech["transcript"][:5000],
                "source_language": speech["language"],
                "english_translation": "",
            }
        if fields.get("source_language") in (None, "", "Unknown"):
            fields["source_language"] = speech["language"]
        if (
            not fields.get("postal_code")
            and fields.get("block_number")
            and fields.get("street_name")
        ):
            fields["postal_code"] = lookup_postal_code(
                fields["block_number"], fields["street_name"]
            )

        return jsonify(
            {
                "success": True,
                "transcript": speech["transcript"],
                "source_language": fields["source_language"],
                "english_translation": fields["english_translation"],
                "fields": {
                    "resident_name": fields["resident_name"],
                    "block_number": fields["block_number"],
                    "street_name": fields["street_name"],
                    "unit_number": fields["unit_number"],
                    "postal_code": fields["postal_code"],
                    "incident_time": fields["incident_time"],
                    "observation": fields["observation"],
                },
            }
        )
    except Exception as exc:
        return (
            jsonify(
                {
                    "error": str(exc)[:300]
                    or "The voice note could not be processed."
                }
            ),
            502,
        )
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": "Recording is too large. Keep it under 10 MB."}), 413


@app.route("/reports/<int:report_id>/assign", methods=["POST"])
@admin_only
def assign_report(report_id):
    report = db.get_or_404(Report, report_id)
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        raw_ids = payload.get("organisation_ids") or []
        if not isinstance(raw_ids, list):
            return jsonify({"error": "Invalid organisation selection."}), 400
    else:
        raw_ids = request.form.getlist("organisation_ids")
    ids = set()
    for value in raw_ids:
        try:
            ids.add(int(value))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid organisation selection."}), 400
    organisations = (
        Organisation.query.filter(Organisation.id.in_(ids))
        .order_by(Organisation.id)
        .all()
        if ids
        else []
    )
    if len(organisations) != len(ids):
        return jsonify({"error": "One or more organisations were not found."}), 400
    if report.status in ("Pending Review", "Resolved") and not organisations:
        if request.is_json:
            if report.status == "Resolved":
                message = "Select at least one organisation to revert this case to active cases."
            else:
                message = "Select at least one organisation to confirm this report as a case."
            return jsonify({"error": message}), 400
        return redirect(url_for("report_detail", report_id=report.id))
    report.organisations = organisations
    report.status = "Assigned" if organisations else "Pending Review"
    if report.status == "Assigned" and report.profile_id is None:
        profile = ensure_profile_for_report(
            report.resident_name,
            report.address,
            report.concerns,
            report_observation(report),
            report.resident_name_en,
            report.address_en,
        )
        if profile:
            report.profile_id = profile.id
    db.session.commit()
    if request.is_json:
        return jsonify(
            {
                "success": True,
                "status": report.status,
                "organisations": [
                    {"id": organisation.id, "name": organisation.name}
                    for organisation in report.organisations
                ],
            }
        )
    return redirect(url_for("report_detail", report_id=report.id))


@app.route("/reports/<int:report_id>/urgency", methods=["POST"])
@admin_only
def update_urgency(report_id):
    report = db.get_or_404(Report, report_id)
    payload = request.get_json(silent=True) or request.form
    raw = payload.get("urgency_score")
    try:
        score = int(str(raw).strip())
    except (TypeError, ValueError):
        return jsonify({"error": "Urgency must be a whole number from 1 to 10."}), 400
    if score < 1 or score > 10:
        return jsonify({"error": "Urgency must be a whole number from 1 to 10."}), 400
    report.urgency_score = score
    db.session.commit()
    if request.is_json:
        return jsonify({"success": True, "urgency_score": report.urgency_score})
    return redirect(url_for("report_detail", report_id=report.id))


@app.route("/reports/<int:report_id>/notes", methods=["POST"])
@admin_only
def add_report_note(report_id):
    report = db.get_or_404(Report, report_id)
    organisation_id = request.form.get("organisation_id", type=int) or 0
    body = (request.form.get("body") or "").strip()
    organisation = db.session.get(Organisation, organisation_id)
    error = None
    if organisation is None:
        error = "Choose which organisation is leaving this note."
    elif not body:
        error = "Write a note before saving."
    elif len(body) > 2000:
        error = "Notes must be 2,000 characters or fewer."
    if error:
        return (
            render_template(
                "report_detail.html",
                report=report,
                note_error=error,
                note_organisation_id=organisation_id,
                note_body=body,
            ),
            400,
        )
    db.session.add(
        ReportNote(
            report_id=report.id,
            organisation_id=organisation.id,
            body=body,
            created_at=utcnow(),
        )
    )
    db.session.commit()
    return redirect(url_for("report_detail", report_id=report.id) + "#notes")


@app.route("/reports/<int:report_id>/status", methods=["POST"])
@admin_only
def update_status(report_id):
    payload = request.get_json(silent=True) or request.form
    status = (payload.get("status") or "").strip()
    if status not in VALID_STATUSES:
        return jsonify({"error": "Invalid status."}), 400
    report = db.get_or_404(Report, report_id)
    if status == "Pending Review":
        report.organisations = []
    elif status == "Assigned" and not report.organisations:
        return jsonify({"error": "Assign this case to at least one organisation."}), 400
    report.status = status
    db.session.commit()
    return jsonify({"success": True, "status": status})


@app.route("/api/test_ai")
@admin_only
def test_ai():
    state = run_ai_connection_test()
    return jsonify(
        {
            "ok": state["ok"],
            "mode": state["mode"],
            "message": state["message"],
            "checked_at": state["checked_at"],
            "line": ai_test_line(state),
        }
    )


def ensure_schema():
    columns = {column["name"] for column in inspect(db.engine).get_columns("reports")}
    statements = []
    if "incident_time" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN incident_time VARCHAR(100)")
    if "profile_id" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN profile_id INTEGER")
    if "source_language" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN source_language VARCHAR(50)")
    if "translated_text" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN translated_text TEXT")
    if "resident_name_en" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN resident_name_en VARCHAR(100)")
    if "address_en" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN address_en VARCHAR(200)")
    if "voice_note_filename" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN voice_note_filename VARCHAR(255)")
    if "voice_note_mime" not in columns:
        statements.append("ALTER TABLE reports ADD COLUMN voice_note_mime VARCHAR(100)")

    profile_columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("elderly_profiles")
    }
    if "name_en" not in profile_columns:
        statements.append("ALTER TABLE elderly_profiles ADD COLUMN name_en VARCHAR(100)")
    if "address_en" not in profile_columns:
        statements.append("ALTER TABLE elderly_profiles ADD COLUMN address_en VARCHAR(200)")
    if "postal_unit_key" not in profile_columns:
        statements.append(
            "ALTER TABLE elderly_profiles ADD COLUMN postal_unit_key VARCHAR(40)"
        )
    with db.engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_elderly_profiles_postal_unit_key "
                "ON elderly_profiles (postal_unit_key)"
            )
        )


def backfill_postal_unit_keys():
    changed = False
    for profile in ElderlyProfile.query.all():
        key = postal_unit_key(profile.address) or None
        if key and profile.postal_unit_key != key:
            profile.postal_unit_key = key
            changed = True
    if changed:
        db.session.commit()


def init_database():
    with app.app_context():
        db.create_all()
        ensure_schema()
        seed_demo_data()
        seed_organisations()
        backfill_postal_unit_keys()


init_database()
run_ai_connection_test()

if __name__ == "__main__":
    app.run(
        debug=os.getenv("FLASK_DEBUG", "1") == "1",
        port=int(os.getenv("PORT", "5000")),
    )
