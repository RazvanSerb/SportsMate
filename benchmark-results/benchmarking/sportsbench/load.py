import argparse
import asyncio
import json
import random
import time

import aiohttp


class Recorder:
    def __init__(self, t0):
        self.t0 = t0
        self.rows = []

    async def call(self, session, method, url, endpoint, token=None, json_body=None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        start = time.time()
        try:
            async with session.request(method, url, headers=headers, json=json_body) as response:
                await response.read()
                status = response.status
        except (aiohttp.ClientError, asyncio.TimeoutError):
            status = 0
        end = time.time()
        self.rows.append([round(start - self.t0, 4), round((end - start) * 1000, 2), endpoint, status])
        return status


async def think(rng, bounds):
    await asyncio.sleep(rng.uniform(*bounds))


async def flow_user(rec, session, cfg, user, rng, stop_at):
    base = cfg["base_url"]
    token = user["access"]
    pace = cfg["think_s"]
    while time.time() < stop_at:
        event_id = rng.choice(cfg["events"])
        sport = rng.choice(cfg["sports"])
        await rec.call(session, "GET", f"{base}/api/events?sport={sport}", "events_list", token)
        await think(rng, pace)
        await rec.call(session, "GET", f"{base}/api/events/{event_id}", "event_detail", token)
        await think(rng, pace)
        joined = await rec.call(session, "POST", f"{base}/api/events/{event_id}/join", "join", token)
        await think(rng, pace)
        if joined == 200:
            await rec.call(session, "GET", f"{base}/api/messages?channel={event_id}", "messages", token)
            await think(rng, pace)
        await rec.call(session, "GET", f"{base}/api/trust-scores/{user['uid']}", "trust_score", token)
        await think(rng, pace)
        await rec.call(session, "GET", f"{base}/api/friendships", "friendships", token)
        await think(rng, pace)
        await rec.call(session, "GET", f"{base}/api/users/{user['friend']}", "friend_profile", token)
        await think(rng, pace)
        await rec.call(session, "GET", f"{base}/api/events?mine=true", "my_events", token)
        await think(rng, pace)
        if joined in (200, 202):
            await rec.call(session, "DELETE", f"{base}/api/events/{event_id}/leave", "leave", token)
            await think(rng, pace)


async def probe_user(rec, session, cfg, group, user, rng, stop_at):
    base = cfg["base_url"]
    token = user["access"]
    pace = cfg["think_s"]
    pending_leave = []
    while time.time() < stop_at:
        if group == "auth":
            await rec.call(session, "POST", f"{base}/api/auth/refresh", "auth", json_body={"refresh_token": user["refresh"]})
        elif group == "events":
            await rec.call(session, "GET", f"{base}/api/events?sport={rng.choice(cfg['sports'])}", "events", token)
        elif group == "trust":
            await rec.call(session, "GET", f"{base}/api/trust-scores/{user['uid']}", "trust", token)
        elif group == "social":
            await rec.call(session, "GET", f"{base}/api/friendships", "social", token)
        elif group == "join":
            for event_id in list(pending_leave):
                if await rec.call(session, "DELETE", f"{base}/api/events/{event_id}/leave", "leave", token) in (200, 404):
                    pending_leave.remove(event_id)
            event_id = rng.choice([e for e in cfg["events"] if e not in pending_leave])
            if await rec.call(session, "POST", f"{base}/api/events/{event_id}/join", "join", token) in (200, 202):
                pending_leave.append(event_id)
                await think(rng, pace)
                if await rec.call(session, "DELETE", f"{base}/api/events/{event_id}/leave", "leave", token) in (200, 404):
                    pending_leave.remove(event_id)
        await think(rng, pace)


async def run_schedule(schedule, t0, log):
    for item in schedule:
        delay = t0 + item["at"] - time.time()
        if delay > 0:
            await asyncio.sleep(delay)
        started = time.time()
        process = await asyncio.create_subprocess_exec(*item["cmd"], stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        rc = await process.wait()
        log.append({"label": item["label"], "started": round(started - t0, 4), "finished": round(time.time() - t0, 4), "rc": rc})


def percentile(values, q):
    if not values:
        return float("nan")
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q / 100 * (len(ordered) - 1))))]


async def main(cfg):
    timeout = aiohttp.ClientTimeout(total=cfg["timeout_s"])
    connector = aiohttp.TCPConnector(limit=0, ttl_dns_cache=300)
    t0 = time.time()
    rec = Recorder(t0)
    result = {"t0": t0, "mode": cfg["mode"]}
    async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
        if cfg["mode"] == "flow":
            stop_at = t0 + cfg["duration_s"]
            tasks = []
            for i, user in enumerate(cfg["users"][: cfg["vus"]]):
                rng = random.Random(f"{cfg['seed']}-{i}")
                tasks.append(asyncio.create_task(flow_user(rec, session, cfg, user, rng, stop_at)))
                await asyncio.sleep(cfg.get("spawn_s", 0.02))
            await asyncio.gather(*tasks)
        elif cfg["mode"] == "faults":
            stop_at = t0 + cfg["duration_s"]
            schedule_log = []
            tasks = [asyncio.create_task(run_schedule(cfg["schedule"], t0, schedule_log))]
            users = iter(cfg["users"])
            for group in cfg["groups"]:
                for i in range(cfg["probes"]):
                    rng = random.Random(f"{cfg['seed']}-{group}-{i}")
                    tasks.append(asyncio.create_task(probe_user(rec, session, cfg, group, next(users), rng, stop_at)))
            await asyncio.gather(*tasks)
            result["schedule"] = schedule_log
        elif cfg["mode"] == "ramp":
            tasks, steps = [], []
            stop_event = asyncio.Event()
            far = t0 + 10**6

            async def late_start(user, rng):
                await asyncio.sleep(rng.uniform(0, cfg.get("stagger_s", 0)))
                await flow_user(rec, session, cfg, user, rng, far)

            async def ramp_user(i, user):
                rng = random.Random(f"{cfg['seed']}-{i}")
                stop_task = asyncio.create_task(stop_event.wait())
                work = asyncio.create_task(late_start(user, rng))
                await asyncio.wait({stop_task, work}, return_when=asyncio.FIRST_COMPLETED)
                work.cancel()
                stop_task.cancel()

            for target in cfg["steps"]:
                step_start = time.time()
                while len(tasks) < min(target, len(cfg["users"])):
                    i = len(tasks)
                    tasks.append(asyncio.create_task(ramp_user(i, cfg["users"][i])))
                    await asyncio.sleep(cfg.get("spawn_s", 0.01))
                await asyncio.sleep(max(0.0, step_start + cfg["settle_s"] - time.time()))
                window_start = time.time() - t0
                await asyncio.sleep(cfg["measure_s"])
                window_end = time.time() - t0
                done = [r for r in rec.rows if window_start <= r[0] <= window_end]
                latencies = [r[1] for r in done]
                errors = sum(1 for r in done if not 200 <= r[3] < 300)
                p95 = percentile(latencies, 95)
                error_rate = errors / len(done) if done else 1.0
                steps.append({"users": len(tasks), "start": window_start, "end": window_end, "p95_ms": p95, "error_rate": error_rate})
                if p95 > cfg["slo_p95_ms"] or error_rate > cfg["slo_error_rate"]:
                    break
            await asyncio.sleep(cfg["timeout_s"])
            stop_event.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            result["steps"] = steps
    result["requests"] = rec.rows
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config")
    parser.add_argument("output")
    args = parser.parse_args()
    with open(args.config) as f:
        config = json.load(f)
    output = asyncio.run(main(config))
    with open(args.output, "w") as f:
        json.dump(output, f)
