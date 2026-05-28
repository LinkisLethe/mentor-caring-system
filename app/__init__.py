"""Create and configure the Flask application for the MCS demo system."""

import os
from pathlib import Path

from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from dotenv import load_dotenv


db = SQLAlchemy()


def register_blueprints(app):
    from app.controller.admin_controller import admin_bp
    from app.controller.auth_controller import auth_bp
    from app.controller.communication_controller import communication_bp
    from app.controller.coordinator_controller import coordinator_bp
    from app.controller.faculty_consultant_controller import faculty_consultant_bp
    from app.controller.import_export_controller import import_export_bp
    from app.controller.main_controller import main_bp
    from app.controller.mentor_controller import mentor_bp
    from app.controller.student_controller import student_bp
    from app.controller.supporting_staff_controller import supporting_staff_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(communication_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(faculty_consultant_bp)
    app.register_blueprint(mentor_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(coordinator_bp)
    app.register_blueprint(supporting_staff_bp)
    app.register_blueprint(import_export_bp)


def create_app():
    _load_env_files()
    app = Flask(__name__)
    app.config.from_object("app.config.secure.Config")

    db.init_app(app)
    _ensure_instance_folders(app)
    with app.app_context():
        _ensure_sqlite_schema_compat()
    register_blueprints(app)
    register_template_helpers(app)
    register_error_handlers(app)

    return app


def _load_env_files():
    project_root = Path(__file__).resolve().parents[1]
    repo_root = project_root.parent
    load_dotenv(repo_root / ".env")
    load_dotenv(project_root / ".env", override=True)


def _ensure_instance_folders(app):
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["INSTANCE_FOLDER"], exist_ok=True)


def _ensure_sqlite_schema_compat():
    if db.engine.dialect.name != "sqlite":
        return
    import app.models  # noqa: F401

    db.create_all()
    _ensure_column("time_slots", "faculty_member_id", "INTEGER")
    _ensure_column("appointments", "faculty_member_id", "INTEGER")
    _ensure_column("mentors", "major_id", "INTEGER")
    if _column_not_null("time_slots", "mentor_id"):
        _rebuild_time_slots_for_faculty_member_hosts()
    if _column_not_null("appointments", "mentor_id"):
        _rebuild_appointments_for_faculty_member_hosts()
    db.session.execute(db.text(
        "UPDATE time_slots SET faculty_member_id = mentor_id "
        "WHERE faculty_member_id IS NULL AND mentor_id IS NOT NULL"
    ))
    db.session.execute(db.text(
        "UPDATE appointments SET faculty_member_id = mentor_id "
        "WHERE faculty_member_id IS NULL AND mentor_id IS NOT NULL"
    ))
    db.session.commit()


def _ensure_column(table_name, column_name, column_type):
    columns = {
        row[1]
        for row in db.session.execute(db.text(f"PRAGMA table_info({table_name})")).fetchall()
    }
    if column_name not in columns:
        db.session.execute(db.text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))


def _column_not_null(table_name, column_name):
    for row in db.session.execute(db.text(f"PRAGMA table_info({table_name})")).fetchall():
        if row[1] == column_name:
            return bool(row[3])
    return False


def _rebuild_time_slots_for_faculty_member_hosts():
    db.session.execute(db.text("PRAGMA foreign_keys=OFF"))
    db.session.execute(db.text(
        """
        CREATE TABLE IF NOT EXISTS time_slots_new (
            create_time DATETIME NOT NULL,
            status VARCHAR(20) NOT NULL,
            slot_id INTEGER NOT NULL,
            mentor_id INTEGER,
            faculty_member_id INTEGER,
            start_time DATETIME NOT NULL,
            end_time DATETIME NOT NULL,
            slot_status VARCHAR(30) NOT NULL,
            PRIMARY KEY (slot_id),
            FOREIGN KEY(mentor_id) REFERENCES mentors (faculty_member_id),
            FOREIGN KEY(faculty_member_id) REFERENCES faculty_members (faculty_member_id)
        )
        """
    ))
    db.session.execute(db.text(
        """
        INSERT INTO time_slots_new
            (create_time, status, slot_id, mentor_id, faculty_member_id, start_time, end_time, slot_status)
        SELECT create_time, status, slot_id, mentor_id, COALESCE(faculty_member_id, mentor_id),
               start_time, end_time, slot_status
        FROM time_slots
        """
    ))
    db.session.execute(db.text("DROP TABLE time_slots"))
    db.session.execute(db.text("ALTER TABLE time_slots_new RENAME TO time_slots"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_mentor_id ON time_slots (mentor_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_faculty_member_id ON time_slots (faculty_member_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_start_time ON time_slots (start_time)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_end_time ON time_slots (end_time)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_slot_status ON time_slots (slot_status)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_time_slots_status ON time_slots (status)"))
    db.session.execute(db.text("PRAGMA foreign_keys=ON"))


def _rebuild_appointments_for_faculty_member_hosts():
    db.session.execute(db.text("PRAGMA foreign_keys=OFF"))
    db.session.execute(db.text(
        """
        CREATE TABLE IF NOT EXISTS appointments_new (
            create_time DATETIME NOT NULL,
            status VARCHAR(20) NOT NULL,
            appointment_id INTEGER NOT NULL,
            slot_id INTEGER NOT NULL,
            student_id VARCHAR(30) NOT NULL,
            mentor_id INTEGER,
            faculty_member_id INTEGER,
            venue VARCHAR(255),
            appointment_status VARCHAR(30) NOT NULL,
            notification_status VARCHAR(30) NOT NULL,
            requested_at DATETIME NOT NULL,
            venue_informed_at DATETIME,
            completed_at DATETIME,
            cancelled_at DATETIME,
            PRIMARY KEY (appointment_id),
            UNIQUE (slot_id),
            FOREIGN KEY(slot_id) REFERENCES time_slots (slot_id),
            FOREIGN KEY(student_id) REFERENCES students (student_id),
            FOREIGN KEY(mentor_id) REFERENCES mentors (faculty_member_id),
            FOREIGN KEY(faculty_member_id) REFERENCES faculty_members (faculty_member_id)
        )
        """
    ))
    db.session.execute(db.text(
        """
        INSERT INTO appointments_new
            (create_time, status, appointment_id, slot_id, student_id, mentor_id,
             faculty_member_id, venue, appointment_status, notification_status,
             requested_at, venue_informed_at, completed_at, cancelled_at)
        SELECT create_time, status, appointment_id, slot_id, student_id, mentor_id,
               COALESCE(faculty_member_id, mentor_id), venue, appointment_status,
               notification_status, requested_at, venue_informed_at, completed_at, cancelled_at
        FROM appointments
        """
    ))
    db.session.execute(db.text("DROP TABLE appointments"))
    db.session.execute(db.text("ALTER TABLE appointments_new RENAME TO appointments"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_slot_id ON appointments (slot_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_student_id ON appointments (student_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_mentor_id ON appointments (mentor_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_faculty_member_id ON appointments (faculty_member_id)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_appointment_status ON appointments (appointment_status)"))
    db.session.execute(db.text("CREATE INDEX IF NOT EXISTS ix_appointments_status ON appointments (status)"))
    db.session.execute(db.text("PRAGMA foreign_keys=ON"))


def register_template_helpers(app):
    @app.context_processor
    def inject_user_context():
        from app.utils.access_control import current_user, user_roles

        user = current_user()
        return {
            "current_user": user,
            "current_roles": sorted(user_roles(user)),
        }


def register_error_handlers(app):
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html", error=error), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html", error=error), 404

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("warning.html", message=getattr(error, "description", "Bad request.")), 400

    @app.errorhandler(ValueError)
    def validation_error(error):
        db.session.rollback()
        return render_template("warning.html", message=str(error)), 400

    @app.errorhandler(IntegrityError)
    def integrity_error(error):
        db.session.rollback()
        message = _friendly_integrity_message(error)
        return render_template("warning.html", message=message), 400


def _friendly_integrity_message(error):
    raw = str(getattr(error, "orig", error))
    lowered = raw.lower()
    if "duplicate" in lowered or "unique" in lowered:
        return (
            "This data already exists. Please use a different name/code/email/account, "
            "or update the existing row instead of creating a duplicate."
        )
    if "foreign key" in lowered:
        return "The selected related record does not exist or cannot be used."
    if "cannot be null" in lowered or "not null" in lowered:
        return "A required field is missing. Please complete the form and try again."
    return "The database rejected this operation. Please check the form data and try again."
