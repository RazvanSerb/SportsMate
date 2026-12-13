import json
import logging
import os
from datetime import datetime, timezone

from flask import Flask, jsonify
from sqlalchemy import text
from sqlalchemy.pool import StaticPool

from database import db, migrate

from auth_service import auth_bp
from circuit_breaker import CircuitBreaker
from event_repository import DatabaseEventRepository
from event_service import events_bp
from scoring import create_strategy
from social_service import social_bp
from trust_repository import DatabaseTrustRepository
from trust_service import trust_bp, SCORE_MIN, SCORE_MAX

def create_app(event_repository=None, trust_repository=None):
    app = Flask(__name__)

    service_name = os.environ.get("SERVICE_NAME", "monolith")

    class JSONFormatter(logging.Formatter):
        def format(self, record):
            log_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "service": service_name,
                "message": record.getMessage(),
                "logger": record.name,
            }
            if record.exc_info and record.exc_info[0] is not None:
                log_record["exception"] = self.formatException(record.exc_info)
            return json.dumps(log_record)

    app.json.sort_keys = False
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.INFO)

    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://sportsmate_manager:sportsmate_secret@postgres:5432/sportsmate_db",
    )
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    if database_url.startswith("sqlite"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "connect_args": {"check_same_thread": False},
            "poolclass": StaticPool,
        }

    app.config["JWT_SECRET"] = os.environ["JWT_SECRET"]
    app.config["JWT_EXP_MINUTES"] = int(os.environ.get("JWT_EXP", "60"))
    app.config["REFRESH_SECRET"] = os.environ.get(
        "REFRESH_SECRET", app.config["JWT_SECRET"] + "_refresh"
    )
    app.config["REFRESH_EXP_DAYS"] = int(os.environ.get("REFRESH_EXP", "7"))
    app.config["TRUST_THRESHOLD"] = float(os.environ.get("TRUST_THRESHOLD", "3.0"))
    app.config["TRUST_DEFAULT_SCORE"] = float(os.environ.get("TRUST_DEFAULT_SCORE", "5.0"))
    app.config["TRUST_ATTENDANCE_WEIGHT"] = float(os.environ.get("TRUST_ATTENDANCE_WEIGHT", "0.4"))
    app.config["TRUST_FEEDBACK_WEIGHT"] = float(os.environ.get("TRUST_FEEDBACK_WEIGHT", "0.6"))
    app.config["TRUST_LOW_THRESHOLD"] = float(os.environ.get("TRUST_LOW_THRESHOLD", "3.0"))
    app.config["TRUST_SCORING_STRATEGY"] = os.environ.get("TRUST_SCORING_STRATEGY", "weighted")
    app.config["TRUST_CB_FAILURE_THRESHOLD"] = int(os.environ.get("TRUST_CB_FAILURE_THRESHOLD", "3"))
    app.config["TRUST_CB_RESET_TIMEOUT"] = float(os.environ.get("TRUST_CB_RESET_TIMEOUT", "30"))
    app.config["MESSAGE_MAX_CHARS"] = int(os.environ.get("MESSAGE_MAX_CHARS", "1000"))
    app.config["PRIVATE_CODE_MAX_ATTEMPTS"] = int(os.environ.get("PRIVATE_CODE_MAX_ATTEMPTS", "5"))
    app.config["PRIVATE_CODE_WINDOW_SECONDS"] = int(os.environ.get("PRIVATE_CODE_WINDOW_SECONDS", "600"))

    app.extensions["event_repository"] = event_repository or DatabaseEventRepository()
    app.extensions["trust_repository"] = trust_repository or DatabaseTrustRepository()
    app.extensions["trust_scoring_strategy"] = create_strategy(
        app.config["TRUST_SCORING_STRATEGY"],
        app.config["TRUST_DEFAULT_SCORE"],
        SCORE_MIN,
        SCORE_MAX,
        app.config["TRUST_ATTENDANCE_WEIGHT"],
        app.config["TRUST_FEEDBACK_WEIGHT"],
    )
    app.extensions["trust_breaker"] = CircuitBreaker(
        "trust",
        failure_threshold=app.config["TRUST_CB_FAILURE_THRESHOLD"],
        reset_timeout=app.config["TRUST_CB_RESET_TIMEOUT"],
        logger=app.logger,
    )

    db.init_app(app)
    migrate.init_app(app, db)

    app.register_blueprint(auth_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(trust_bp)
    app.register_blueprint(social_bp)

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "error": "resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"success": False, "error": "method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(e):
        app.logger.error(f"internal server error: {e}")
        return jsonify({"success": False, "error": "internal server error"}), 500

    with app.app_context():
        db.create_all()
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE events ADD COLUMN IF NOT EXISTS private_code VARCHAR(128)"))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS favourite_sport VARCHAR(50)"))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(500)"))
                conn.commit()
        except Exception as e:
            app.logger.warning(f"schema migration check failed (non-fatal): {e}")

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5000)
