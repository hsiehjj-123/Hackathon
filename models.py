from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    # Naive UTC: SQLite stores datetimes without timezone info, so keep everything naive.
    return datetime.now(timezone.utc).replace(tzinfo=None)


report_assignments = db.Table(
    "report_assignments",
    db.Column("report_id", db.Integer, db.ForeignKey("reports.id"), primary_key=True),
    db.Column(
        "organisation_id",
        db.Integer,
        db.ForeignKey("organisations.id"),
        primary_key=True,
    ),
    db.Column("assigned_at", db.DateTime, nullable=False, default=utcnow),
)


class Organisation(db.Model):
    __tablename__ = "organisations"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)

    reports = db.relationship(
        "Report",
        secondary=report_assignments,
        backref=db.backref("organisations", lazy="selectin"),
        lazy="selectin",
    )


class ElderlyProfile(db.Model):
    __tablename__ = "elderly_profiles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    name_en = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(200), nullable=False)
    address_en = db.Column(db.String(200), nullable=True)
    address_key = db.Column(db.String(200), nullable=True, index=True)
    postal_unit_key = db.Column(db.String(40), nullable=True, index=True)
    name_key = db.Column(db.String(100), nullable=True, index=True)
    situation = db.Column(db.Text, nullable=True)
    concerns = db.Column(db.JSON, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    reports = db.relationship("Report", backref="profile", lazy="dynamic")

    @property
    def display_name(self):
        return self.name_en or self.name

    @property
    def display_address(self):
        return self.address_en or self.address


class Report(db.Model):
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    reporter_name = db.Column(db.String(100), nullable=False)
    raw_text = db.Column(db.Text, nullable=False)

    resident_name = db.Column(db.String(100), nullable=True)
    resident_name_en = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(200), nullable=True)
    address_en = db.Column(db.String(200), nullable=True)
    incident_time = db.Column(db.String(100), nullable=True)
    concerns = db.Column(db.JSON, nullable=True)
    urgency_score = db.Column(db.Integer, nullable=True)
    ai_reasoning = db.Column(db.Text, nullable=True)
    source_language = db.Column(db.String(50), nullable=True)
    translated_text = db.Column(db.Text, nullable=True)
    voice_note_filename = db.Column(db.String(255), nullable=True)
    voice_note_mime = db.Column(db.String(100), nullable=True)

    status = db.Column(db.String(50), nullable=False, default="Pending Review")
    profile_id = db.Column(
        db.Integer, db.ForeignKey("elderly_profiles.id"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    notes = db.relationship(
        "ReportNote",
        back_populates="report",
        lazy="selectin",
        order_by="ReportNote.id.desc()",
    )

    @property
    def display_name(self):
        return self.resident_name_en or self.resident_name

    @property
    def display_address(self):
        return self.address_en or self.address


class ReportNote(db.Model):
    __tablename__ = "report_notes"

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(
        db.Integer, db.ForeignKey("reports.id"), nullable=False, index=True
    )
    organisation_id = db.Column(
        db.Integer, db.ForeignKey("organisations.id"), nullable=False
    )
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    report = db.relationship("Report", back_populates="notes")
    organisation = db.relationship("Organisation")
