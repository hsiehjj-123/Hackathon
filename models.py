from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    # Naive UTC: SQLite stores datetimes without timezone info, so keep everything naive.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ElderlyProfile(db.Model):
    __tablename__ = "elderly_profiles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200), nullable=False)
    address_key = db.Column(db.String(200), nullable=True, index=True)
    name_key = db.Column(db.String(100), nullable=True, index=True)
    situation = db.Column(db.Text, nullable=True)
    concerns = db.Column(db.JSON, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    reports = db.relationship("Report", backref="profile", lazy="dynamic")


class Report(db.Model):
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    reporter_name = db.Column(db.String(100), nullable=False)
    raw_text = db.Column(db.Text, nullable=False)

    resident_name = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(200), nullable=True)
    incident_time = db.Column(db.String(100), nullable=True)
    concerns = db.Column(db.JSON, nullable=True)
    urgency_score = db.Column(db.Integer, nullable=True)
    ai_reasoning = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(50), nullable=False, default="Pending Review")
    profile_id = db.Column(
        db.Integer, db.ForeignKey("elderly_profiles.id"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
