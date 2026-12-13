import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
import requests

from . import config as cfg
from .seed import seed_sql, username

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
UNITS = {"B": 1 / 2**20, "KiB": 1 / 1024, "kB": 1 / 1024, "MiB": 1, "MB": 1, "GiB": 1024, "GB": 1024}


def kind(variant):
    return cfg.VARIANTS[variant]["kind"]


def app_services(variant):
    return cfg.APP_SERVICES[kind(variant)]


def project(variant):
    return f"smb-{variant}"


def container(variant, service):
    return f"{project(variant)}-{service}-1"


def containers(variant, services=None):
    return [container(variant, s) for s in (services or cfg.INFRA_SERVICES + app_services(variant))]


def compose_env(variant):
    env = dict(os.environ)
    env.update({
        "JWT_SECRET": cfg.JWT_SECRET,
        "REFRESH_SECRET": cfg.REFRESH_SECRET,
        "DB_PASSWORD": cfg.DB_PASSWORD,
        "REGISTRY": "sportsbench",
        "TAG": variant,
    })
    return env


def compose(variant, *args, check=True, capture=True):
    command = [
        "docker", "compose", "-p", project(variant),
        "-f", str(cfg.ROOT / variant / "docker-compose.yml"),
        "-f", str(cfg.BENCH / "compose" / f"{kind(variant)}.yml"),
        *args,
    ]
    return subprocess.run(command, env=compose_env(variant), check=check, capture_output=capture, text=True)


def docker(*args, check=True):
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True)


def docker_info():
    info = json.loads(docker("info", "--format", "{{json .}}").stdout)
    return {
        "docker": info.get("ServerVersion"),
        "cpus": info.get("NCPU"),
        "memory_gib": round(info.get("MemTotal", 0) / 2**30, 2),
        "os": info.get("OperatingSystem"),
    }


def build(variant):
    compose(variant, "build", *app_services(variant))
    compose(variant, "pull", "--quiet", *cfg.INFRA_SERVICES)


def mint_token(uid):
    now = datetime.now(timezone.utc)
    claims = {"sub": str(uid), "uid": uid, "username": username(uid), "email": f"{username(uid)}@bench.local",
              "iss": "sportsmate-auth", "iat": now - timedelta(minutes=1), "exp": now + timedelta(hours=1)}
    return jwt.encode(claims, cfg.JWT_SECRET, algorithm="HS256")


def probe(timeout=2):
    headers = {"Authorization": f"Bearer {mint_token(cfg.ORGANIZERS + 1)}"}
    checks = [
        ("POST", "/api/auth/login", {"json": {"username": "nobody", "password": "nobody1"}}, {401}),
        ("GET", "/api/events", {"headers": headers}, {200}),
        ("GET", f"/api/trust-scores/{cfg.ORGANIZERS + 1}", {"headers": headers}, {200, 404}),
        ("GET", "/api/friendships", {"headers": headers}, {200, 404}),
    ]
    for method, path, kwargs, expected in checks:
        try:
            response = requests.request(method, cfg.BASE_URL + path, timeout=timeout, **kwargs)
        except requests.RequestException:
            return False
        if response.status_code not in expected:
            return False
    return True


def wait_ready(timeout=240, interval=0.1):
    start = time.perf_counter()
    deadline = start + timeout
    while time.perf_counter() < deadline:
        if probe():
            return time.perf_counter() - start
        time.sleep(interval)
    raise TimeoutError("the stack did not become ready")


def up(variant):
    compose(variant, "up", "-d", "--no-build", *cfg.INFRA_SERVICES, *app_services(variant))
    wait_ready()
    reset_db(variant)


def down(variant):
    compose(variant, "down", "-v", "--remove-orphans", check=False)


def down_all():
    for variant in cfg.ORDER:
        down(variant)


def reset_db(variant):
    subprocess.run(
        ["docker", "exec", "-i", container(variant, "postgres"),
         "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "sportsmate_manager", "-d", "sportsmate_db"],
        input=seed_sql(), check=True, capture_output=True, text=True,
    )


def stop(variant, services, grace=0):
    docker("stop", "-t", str(grace), *containers(variant, services))


def start(variant, services):
    names = containers(variant, services)
    with ThreadPoolExecutor(len(names)) as pool:
        list(pool.map(lambda name: docker("start", name), names))


def measure_startup(variant):
    stop(variant, app_services(variant), grace=10)
    t0 = time.perf_counter()
    start(variant, app_services(variant))
    return time.perf_counter() - t0 + wait_ready(timeout=240, interval=0.05)


def login_all(user_ids, concurrency=16):
    def one(uid):
        for _ in range(5):
            try:
                response = requests.post(cfg.BASE_URL + "/api/auth/login",
                                         json={"username": username(uid), "password": cfg.PASSWORD}, timeout=120)
                if response.status_code == 200:
                    data = response.json()["data"]
                    return uid, {"access": data["access_token"], "refresh": data["refresh_token"]}
            except requests.RequestException:
                pass
            time.sleep(1)
        raise RuntimeError(f"login failed for user {uid}")

    with ThreadPoolExecutor(concurrency) as pool:
        return dict(pool.map(one, user_ids))


def parse_mem(text):
    value = text.split("/")[0].strip()
    match = re.match(r"([\d.]+)\s*([A-Za-z]+)", value)
    return float(match.group(1)) * UNITS.get(match.group(2), 1) if match else float("nan")


class ResourceSampler:
    def __init__(self, names):
        self.names = names
        self.samples = []
        self._process = None
        self._thread = None

    def __enter__(self):
        self._process = subprocess.Popen(
            ["docker", "stats", "--format", "{{json .}}", *self.names],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        return self

    def _read(self):
        for line in self._process.stdout:
            line = ANSI.sub("", line).strip()
            if not line.startswith("{"):
                continue
            try:
                row = json.loads(line)
                self.samples.append({
                    "t": time.time(),
                    "name": row["Name"],
                    "cpu": float(row["CPUPerc"].rstrip("%") or 0),
                    "mem_mb": parse_mem(row["MemUsage"]),
                })
            except (KeyError, ValueError):
                continue

    def __exit__(self, *exc):
        self._process.terminate()
        self._process.wait(timeout=10)
        self._thread.join(timeout=5)

    def window(self, t0, t1):
        return [s for s in self.samples if t0 <= s["t"] <= t1]
