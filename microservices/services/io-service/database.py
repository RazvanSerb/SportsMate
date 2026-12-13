from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

db = SQLAlchemy()
migrate = Migrate()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    pass_hash = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    favourite_sport = db.Column(db.String(50), nullable=True)
    avatar_url = db.Column(db.String(500), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "created_at": self.created_at.isoformat(),
            "favourite_sport": self.favourite_sport,
            "avatar_url": self.avatar_url,
        }


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    sport = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    start_time = db.Column(db.DateTime(timezone=True), nullable=False)
    end_time = db.Column(db.DateTime(timezone=True), nullable=False)
    max_players = db.Column(db.Integer, nullable=False)
    visibility = db.Column(db.String(20), default="public", nullable=False)
    private_code = db.Column(db.String(128), nullable=True)
    status = db.Column(db.String(20), default="open", nullable=False)

    owner = db.relationship("User", backref="owned_events", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "owner_id": self.owner_id,
            "sport": self.sport,
            "location": self.location,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat(),
            "max_players": self.max_players,
            "visibility": self.visibility,
            "private_code": self.private_code,
            "status": self.status,
        }


class EventParticipant(db.Model):
    __tablename__ = "event_participants"

    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    role = db.Column(db.String(20), default="player", nullable=False)
    status = db.Column(db.String(20), default="confirmed", nullable=False)
    joined_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    event = db.relationship("Event", backref="participants", lazy=True)
    user = db.relationship("User", backref="participations", lazy=True)

    def to_dict(self):
        return {
            "event_id": self.event_id,
            "user_id": self.user_id,
            "role": self.role,
            "status": self.status,
            "joined_at": self.joined_at.isoformat(),
        }


class Friendship(db.Model):
    __tablename__ = "friendships"

    id = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    addressee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    requester = db.relationship("User", foreign_keys=[requester_id], backref="sent_requests", lazy=True)
    addressee = db.relationship("User", foreign_keys=[addressee_id], backref="received_requests", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "requester_id": self.requester_id,
            "addressee_id": self.addressee_id,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
        }


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    event = db.relationship("Event", backref="messages", lazy=True)
    sender = db.relationship("User", backref="messages", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "event_id": self.event_id,
            "sender_id": self.sender_id,
            "body": self.body,
            "created_at": self.created_at.isoformat(),
        }


class Feedback(db.Model):
    __tablename__ = "feedback"

    id = db.Column(db.Integer, primary_key=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reviewee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    reviewer = db.relationship("User", foreign_keys=[reviewer_id], backref="given_feedback", lazy=True)
    reviewee = db.relationship("User", foreign_keys=[reviewee_id], backref="received_feedback", lazy=True)
    event = db.relationship("Event", backref="feedback", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "reviewer_id": self.reviewer_id,
            "reviewee_id": self.reviewee_id,
            "event_id": self.event_id,
            "score": self.score,
            "created_at": self.created_at.isoformat(),
        }


class TrustScore(db.Model):
    __tablename__ = "trust_scores"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    score = db.Column(db.Float, default=5.0, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    user = db.relationship("User", backref="trust_score", uselist=False, lazy=True)

    def to_dict(self):
        return {
            "user_id": self.user_id,
            "score": self.score,
            "updated_at": self.updated_at.isoformat(),
        }
