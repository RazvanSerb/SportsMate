import os
import logging
import json
from datetime import datetime, timezone
from flask import Flask, jsonify
from database import db, migrate

def create_app():
    app = Flask(__name__)

    service_name = os.environ.get("SERVICE_NAME", "io-service")

    # Configure structured JSON logging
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

    # Database configuration
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "postgresql://sportsmate_manager:sportsmate_secret@postgres:5432/sportsmate_db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # Register blueprints
    from blueprints.users import users_bp
    app.register_blueprint(users_bp)
    from blueprints.events import events_bp
    app.register_blueprint(events_bp)
    from blueprints.participants import participants_bp
    app.register_blueprint(participants_bp)
    from blueprints.friendships import friendships_bp
    app.register_blueprint(friendships_bp)
    from blueprints.messages import messages_bp
    app.register_blueprint(messages_bp)
    from blueprints.feedback import feedback_bp
    app.register_blueprint(feedback_bp)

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

    # Create database tables
    with app.app_context():
        db.create_all()
        try:
            from sqlalchemy import text
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE events ADD COLUMN IF NOT EXISTS private_code VARCHAR(128)"))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS favourite_sport VARCHAR(50)"))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(500)"))
                conn.commit()
        except Exception as e:
            app.logger.warning(f"schema migration check failed (non-fatal): {e}")

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000)
