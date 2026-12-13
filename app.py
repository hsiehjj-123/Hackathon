import os
import re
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

from ai import DASHSCOPE_AVAILABLE, DASHSCOPE_MODEL, analyse_report, check_qwen
from models import ElderlyProfile, Report, db, utcnow
from seed import seed_demo_data

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "eldercare-local-dev-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///eldercare.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
os.makedirs(app.instance_path, exist_ok=True)
db.init_app(app)

ACTIVE_STATUSES = ("Pending Review", "Assigned")
VALID_STATUSES = ("Pending Review", "Assigned", "Resolved")
STATUS_BADGES = {
    "Pending Review": "text-bg-secondary",
    "Assigned": "text-bg-primary",
    "Resolved": "text-bg-success",
}


def api_key():
    return os.getenv("DASHSCOPE_API_KEY", "").strip()


def ai_configured():
    return bool(api_key()) and DASHSCOPE_AVAILABLE


def current_mode():
    return "user" if session.get("mode") == "user" else "admin"


def admin_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_mode() != "admin":
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Switch to admin mode to use this feature."}), 403
            return redirect(url_for("user_home"))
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
    if score is not None and score >= 8:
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


def update_profile_from_report(profile, name, address, concerns, observation):
    if not is_unknown(name) and is_unknown(profile.name):
        profile.name = name
        profile.name_key = normalise_key(name)
    if not is_unknown(address) and is_unknown(profile.address):
        profile.address = address
        profile.address_key = normalise_key(address)
    profile.concerns = merge_concerns(profile.concerns, concerns)
    if not (profile.situation or "").strip() and (observation or "").strip():
        profile.situation = observation.strip()
    profile.updated_at = utcnow()


def ensure_profile_for_report(name, address, concerns, observation):
    if is_unknown(name) and is_unknown(address):
        return None
    profile = find_matching_profile(name, address)
    if profile is None:
        profile = ElderlyProfile(
            name=name if not is_unknown(name) else "Unknown",
            address=address if not is_unknown(address) else "Unknown",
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
        update_profile_from_report(profile, name, address, concerns, observation)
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
            report.resident_name, report.address, report.concerns, report.raw_text
        )
        if profile:
            report.profile_id = profile.id
    db.session.commit()


def urgency_meta(score):
    if score is None:
        return {"label": "Unscored", "css": "", "badge": "bg-secondary"}
    if score >= 8:
        return {"label": "Very urgent", "css": "card-urgent", "badge": "bg-danger"}
    if score >= 4:
        return {"label": "Urgent", "css": "card-warning", "badge": "bg-warning text-dark"}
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


@app.route("/mode", methods=["POST"])
def set_mode():
    mode = (request.form.get("mode") or "").strip()
    if mode == "user":
        session["mode"] = "user"
        return redirect(url_for("user_home"))
    if mode == "admin":
        session["mode"] = "admin"
        return redirect(url_for("index"))
    return redirect(
        url_for("user_home") if current_mode() == "user" else url_for("index")
    )


@app.route("/")
@admin_only
def index():
    active = Report.status.in_(ACTIVE_STATUSES)
    today_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    stats = {
        "very_urgent": Report.query.filter(active, Report.urgency_score >= 8).count(),
        "follow_up": Report.query.filter(active, Report.urgency_score.between(4, 7)).count(),
        "resolved": Report.query.filter_by(status="Resolved").count(),
        "processed_today": Report.query.filter(Report.created_at >= today_start).count(),
    }
    reports = Report.query.order_by(Report.created_at.desc()).limit(8).all()
    return render_template("index.html", stats=stats, reports=reports)


@app.route("/reports")
@admin_only
def reports():
    filter_name = request.args.get("filter", "all")
    query = Report.query
    if filter_name == "critical":
        query = query.filter(Report.urgency_score >= 8)
    elif filter_name == "urgent":
        query = query.filter(Report.urgency_score.between(4, 7))
    elif filter_name == "low":
        query = query.filter(Report.urgency_score < 4)
    elif filter_name == "active":
        query = query.filter(Report.status.in_(ACTIVE_STATUSES))
    elif filter_name == "resolved":
        query = query.filter_by(status="Resolved")
    else:
        filter_name = "all"

    counts = {
        "all": Report.query.count(),
        "critical": Report.query.filter(Report.urgency_score >= 8).count(),
        "urgent": Report.query.filter(Report.urgency_score.between(4, 7)).count(),
        "low": Report.query.filter(Report.urgency_score < 4).count(),
        "active": Report.query.filter(Report.status.in_(ACTIVE_STATUSES)).count(),
        "resolved": Report.query.filter_by(status="Resolved").count(),
    }
    items = query.order_by(Report.created_at.desc()).all()
    return render_template("reports.html", reports=items, counts=counts, current_filter=filter_name)


@app.route("/reports/<int:report_id>")
@admin_only
def report_detail(report_id):
    report = db.get_or_404(Report, report_id)
    return render_template("report_detail.html", report=report)


@app.route("/cases")
@admin_only
def cases():
    search_query = (request.args.get("q") or "").strip()
    query = Report.query.filter(Report.status.in_(ACTIVE_STATUSES))
    if search_query:
        term = (
            search_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like = f"%{term}%"
        query = query.filter(
            or_(
                Report.reporter_name.ilike(like, escape="\\"),
                Report.resident_name.ilike(like, escape="\\"),
                Report.address.ilike(like, escape="\\"),
            )
        )
    items = query.order_by(
        Report.urgency_score.desc(), Report.created_at.desc()
    ).all()
    return render_template(
        "cases.html", reports=items, search_query=search_query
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
    emergency = is_emergency(details["urgency_score"], details["concerns"], text)
    try:
        profile = ensure_profile_for_report(
            resident, address, details["concerns"], text
        )
        report = Report(
            reporter_name=reporter,
            raw_text=raw_text,
            resident_name=resident,
            address=address,
            incident_time=incident,
            concerns=details["concerns"],
            urgency_score=details["urgency_score"],
            ai_reasoning=details["ai_reasoning"],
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


@app.route("/reports/<int:report_id>/status", methods=["POST"])
@admin_only
def update_status(report_id):
    payload = request.get_json(silent=True) or request.form
    status = (payload.get("status") or "").strip()
    if status not in VALID_STATUSES:
        return jsonify({"error": "Invalid status."}), 400
    report = db.get_or_404(Report, report_id)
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
    if statements:
        with db.engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))


def init_database():
    with app.app_context():
        db.create_all()
        ensure_schema()
        seed_demo_data()
        backfill_report_profiles()


init_database()

if __name__ == "__main__":
    app.run(
        debug=os.getenv("FLASK_DEBUG", "1") == "1",
        port=int(os.getenv("PORT", "5000")),
    )
