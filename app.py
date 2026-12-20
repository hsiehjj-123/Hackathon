import os
import re
import tempfile
from datetime import datetime, timezone
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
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


def api_key():
    return os.getenv("DASHSCOPE_API_KEY", "").strip()


def ai_configured():
    return bool(api_key()) and DASHSCOPE_AVAILABLE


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


def normalise_key(value):
    key = re.sub(r"[^a-z0-9]+", " ", (value or "").lower())
    key = re.sub(r"\bblk\b", "block", key)
    return re.sub(r"\s+", " ", key).strip()


def find_matching_profile(name, address):
    if not is_unknown(address):
        profile = ElderlyProfile.query.filter_by(
            address_key=normalise_key(address)
        ).first()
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
        profile.address_key = normalise_key(address)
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
            address_key=normalise_key(address),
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


def backfill_report_profiles():
    pending = (
        Report.query.filter(Report.profile_id.is_(None))
        .order_by(Report.created_at.asc())
        .all()
    )
    if not pending:
        return
    for report in pending:
        profile = ensure_profile_for_report(
            report.resident_name,
            report.address,
            report.concerns,
            report.raw_text,
            report.resident_name_en,
            report.address_en,
        )
        if profile:
            report.profile_id = profile.id
    db.session.commit()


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
        address = (request.form.get("address") or "").strip()[:200]
        situation = (request.form.get("situation") or "").strip()[:3000]
        if not (name and address and situation):
            return (
                render_template(
                    "register_elderly.html",
                    error="Please provide the resident's name, address and current situation.",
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

        existing = ElderlyProfile.query.filter_by(
            address_key=normalise_key(address)
        ).first()
        if existing:
            if is_unknown(existing.name):
                existing.name = name
                existing.name_key = normalise_key(name)
            if is_unknown(existing.address):
                existing.address = address
                existing.address_key = normalise_key(address)
            current = (existing.situation or "").strip()
            if situation.lower() not in current.lower():
                existing.situation = f"{current}\n\n{situation}".strip()
            existing.updated_at = utcnow()
            db.session.commit()
            return redirect(url_for("register_elderly", updated=existing.id))

        profile = ElderlyProfile(
            name=name,
            address=address,
            address_key=normalise_key(address),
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


@app.route("/settings")
@admin_only
def settings():
    return render_template(
        "settings.html",
        db_backend=app.config["SQLALCHEMY_DATABASE_URI"].split(":", 1)[0],
        sdk_available=DASHSCOPE_AVAILABLE,
        dashscope_base_url=os.getenv("DASHSCOPE_BASE_URL", "").strip() or "SDK default (China mainland)",
        total_reports=Report.query.count(),
        active_cases=Report.query.filter(Report.status.in_(ACTIVE_STATUSES)).count(),
    )


@app.route("/submit_report", methods=["POST"])
def submit_report():
    reporter = (request.form.get("reporter") or "").strip()[:100] or "Anonymous"
    resident = (request.form.get("resident_name") or "").strip()[:100]
    address = (request.form.get("address") or "").strip()[:200]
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

    raw_text = (
        f"Resident: {resident}\n"
        f"Address: {address}\n"
        f"When it happened: {format_incident(incident)}\n"
        f"Observation: {text}"
    )
    details, mode = analyse_report(raw_text, api_key())
    details["resident_name"] = resident
    details["address"] = address
    name_en = (details.get("resident_name_en") or "").strip()[:100]
    address_en = (details.get("address_en") or "").strip()[:200]
    if is_unknown(name_en):
        name_en = ""
    if is_unknown(address_en):
        address_en = ""
    emergency = is_emergency(details["urgency_score"], details["concerns"], text)
    try:
        profile = ensure_profile_for_report(
            resident, address, details["concerns"], text, name_en, address_en
        )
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
            status="Pending Review",
            profile_id=profile.id if profile else None,
            created_at=utcnow(),
        )
        db.session.add(report)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "The report could not be saved. Please try again."}), 500

    return jsonify(
        {
            "success": True,
            "report_id": report.id,
            "profile_id": profile.id if profile else None,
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

    mime = (upload.mimetype or "").split(";")[0].strip().lower()
    extension = VOICE_MIME_EXTENSIONS.get(mime, "")
    if not extension:
        extension = os.path.splitext(upload.filename)[1].lower().lstrip(".")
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
        if os.path.getsize(path) > 10 * 1024 * 1024:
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
                "address": "",
                "incident_time": "",
                "observation": speech["transcript"][:5000],
                "source_language": speech["language"],
                "english_translation": "",
            }
        if fields.get("source_language") in (None, "", "Unknown"):
            fields["source_language"] = speech["language"]

        return jsonify(
            {
                "success": True,
                "transcript": speech["transcript"],
                "source_language": fields["source_language"],
                "english_translation": fields["english_translation"],
                "fields": {
                    "resident_name": fields["resident_name"],
                    "address": fields["address"],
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
    if report.status == "Resolved":
        return jsonify({"error": "Resolved cases cannot be reassigned."}), 400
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
    if report.status == "Pending Review" and not organisations:
        if request.is_json:
            return jsonify({"error": "Select at least one organisation to confirm this report as a case."}), 400
        return redirect(url_for("report_detail", report_id=report.id))
    report.organisations = organisations
    report.status = "Assigned" if organisations else "Pending Review"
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
    key = api_key()
    if not key:
        return jsonify(
            {
                "ok": False,
                "mode": "demo",
                "message": "No DASHSCOPE_API_KEY configured - the app is running in demo mode with local heuristics.",
            }
        )
    ok, message = check_qwen(key)
    return jsonify({"ok": ok, "mode": "qwen" if ok else "error", "message": message})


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

    profile_columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("elderly_profiles")
    }
    if "name_en" not in profile_columns:
        statements.append("ALTER TABLE elderly_profiles ADD COLUMN name_en VARCHAR(100)")
    if "address_en" not in profile_columns:
        statements.append("ALTER TABLE elderly_profiles ADD COLUMN address_en VARCHAR(200)")
    if statements:
        with db.engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))


def init_database():
    with app.app_context():
        db.create_all()
        ensure_schema()
        seed_demo_data()
        seed_organisations()
        backfill_report_profiles()


init_database()

if __name__ == "__main__":
    app.run(
        debug=os.getenv("FLASK_DEBUG", "1") == "1",
        port=int(os.getenv("PORT", "5000")),
    )
