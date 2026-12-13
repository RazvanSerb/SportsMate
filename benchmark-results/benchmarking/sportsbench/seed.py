import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import bcrypt

from . import config as cfg

CREATED = "2026-01-01T00:00:00+00:00"
FIRST_START = datetime(2030, 1, 1, 18, 0, tzinfo=timezone.utc)


def organizer_ids():
    return list(range(1, cfg.ORGANIZERS + 1))


def player_ids():
    return list(range(cfg.ORGANIZERS + 1, cfg.ORGANIZERS + cfg.PLAYERS + 1))


def username(uid):
    if uid <= cfg.ORGANIZERS:
        return f"org{uid:03d}"
    return f"player{uid - cfg.ORGANIZERS:04d}"


def event_ids():
    return list(range(1, cfg.EVENTS + 1))


def event_sport(event_id):
    return cfg.SPORTS[(event_id - 1) % len(cfg.SPORTS)]


def friends_of(uid):
    k = uid - cfg.ORGANIZERS - 1
    offsets = [o for d in range(1, cfg.FRIENDS_PER_PLAYER // 2 + 1) for o in (d, -d)]
    return [cfg.ORGANIZERS + 1 + (k + o) % cfg.PLAYERS for o in offsets]


def trust_scores():
    rng = random.Random(42)
    scores = {uid: 4.5 for uid in organizer_ids()}
    for uid in player_ids():
        if rng.random() < cfg.LOW_TRUST_SHARE:
            scores[uid] = round(rng.uniform(1.5, 2.9), 2)
        else:
            scores[uid] = round(rng.uniform(3.2, 5.0), 2)
    return scores


def q(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def rows(table, columns, values):
    body = ",\n".join("(" + ", ".join(q(v) for v in row) + ")" for row in values)
    return f"INSERT INTO {table} ({', '.join(columns)}) VALUES\n{body};\n"


@lru_cache(maxsize=1)
def seed_sql():
    pass_hash = bcrypt.hashpw(cfg.PASSWORD.encode(), bcrypt.gensalt(12)).decode()
    users = [
        (uid, username(uid), f"{username(uid)}@bench.local", pass_hash, CREATED, cfg.SPORTS[uid % len(cfg.SPORTS)], None)
        for uid in organizer_ids() + player_ids()
    ]
    scores = trust_scores()
    events, organizers_rows, messages = [], [], []
    for event_id in event_ids():
        owner = (event_id - 1) % cfg.ORGANIZERS + 1
        start = FIRST_START + timedelta(days=event_id)
        events.append((
            event_id, owner, event_sport(event_id), cfg.CITIES[(event_id - 1) // len(cfg.SPORTS) % len(cfg.CITIES)],
            start.isoformat(), (start + timedelta(hours=2)).isoformat(), 1000, "public", None, "open",
        ))
        organizers_rows.append((event_id, owner, "organizer", "confirmed", CREATED))
        messages += [(event_id, owner, f"Mesajul {j} pentru evenimentul {event_id}", CREATED) for j in range(1, cfg.MESSAGES_PER_EVENT + 1)]
    pairs = set()
    for uid in player_ids():
        for friend in friends_of(uid):
            pairs.add((min(uid, friend), max(uid, friend)))
    friendships = [(a, b, "accepted", CREATED) for a, b in sorted(pairs)]
    return "".join([
        "BEGIN;\n",
        "TRUNCATE feedback, messages, friendships, event_participants, trust_scores, events, users RESTART IDENTITY CASCADE;\n",
        rows("users", ["id", "username", "email", "pass_hash", "created_at", "favourite_sport", "avatar_url"], users),
        rows("trust_scores", ["user_id", "score", "updated_at"], [(uid, s, CREATED) for uid, s in scores.items()]),
        rows("events", ["id", "owner_id", "sport", "location", "start_time", "end_time", "max_players", "visibility", "private_code", "status"], events),
        rows("event_participants", ["event_id", "user_id", "role", "status", "joined_at"], organizers_rows),
        rows("friendships", ["requester_id", "addressee_id", "status", "created_at"], friendships),
        rows("messages", ["event_id", "sender_id", "body", "created_at"], messages),
        "SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT MAX(id) FROM users));\n",
        "SELECT setval(pg_get_serial_sequence('events', 'id'), (SELECT MAX(id) FROM events));\n",
        "COMMIT;\n",
    ])
