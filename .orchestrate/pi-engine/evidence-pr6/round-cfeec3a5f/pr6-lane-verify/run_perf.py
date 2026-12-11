"""The PR6 perf probe: per-turn model/key resolution, trunk vs head.

The plan's probe: 100 turns interleaved at trunk through the payload params
path and at head through the resolve route. Both sides run a full agent turn
against the same scripted catalog upstream, the same model preset, and the
same fresh-chat-per-turn shape, so the wall-time delta carries the handoff's
per-turn overhead (envelope build, key-route fetch, per-turn controller sync).

The trunk-baseline rules record first (10 turns), then the sides alternate in
rounds of ten until each side holds 100 measured turns.

Run: /tmp/open-webui-tests/.venv/bin/python /tmp/pr6-lane-verify/run_perf.py
"""

from __future__ import annotations

import contextlib
import json
import os
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr6-lane-verify")

import httpx

from harness import upstream as reply_module
from harness.instance import launch
from harness.upstream import serve as serve_upstream
from integration.chat import agent_model_handoff as handoff

OUT = Path("/tmp/swarm-pr6/perf")
OUT.mkdir(parents=True, exist_ok=True)
LANE = Path("/tmp/pr6-perf-lane")
LANE.mkdir(parents=True, exist_ok=True)

AGENT_MODEL = handoff.AGENT_MODEL
SIDECAR_PORT = handoff.SIDECAR_PORT

TRUNK_BACKEND = Path("/tmp/perf-trunk")
HEAD_BACKEND = Path("/tmp/pr6-work")

TURNS_PER_SIDE_PER_ROUND = 10
ROUNDS = 10  # 10 x 10 = 100 measured turns per side, plus the 10-turn baseline
RULE_MS = 50.0


def log(message: str) -> None:
    print(f"[perf] {message}", flush=True)


def boot_sidecar(catalog_base: str, checkout: Path) -> None:
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    time.sleep(1.2)
    agent_dir = LANE / "agent_dir"
    agent_dir.mkdir(exist_ok=True)
    models_json = {
        "providers": {
            "fake": {
                "baseUrl": catalog_base,
                "api": "openai-completions",
                "apiKey": "lane-dummy",
                "models": [
                    {
                        "id": "mock-model",
                        "name": "Mock Model",
                        "input": ["text"],
                        "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                        "contextWindow": 32000,
                        "maxTokens": 8192,
                        "reasoning": False,
                    }
                ],
            }
        }
    }
    (agent_dir / "models.json").write_text(json.dumps(models_json))
    (agent_dir / "auth.json").write_text("{}")
    env = {
        **os.environ,
        "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
        "AGENT_SIDECAR_HOST": "127.0.0.1",
        "AGENT_SIDECAR_AGENT_DIR": str(agent_dir),
        "AGENT_SIDECAR_MODEL": "fake/mock-model",
        "AGENT_SIDECAR_CWD": str(LANE),
        "AGENT_SESSIONS": str(LANE / "agent_sessions"),
    }
    (LANE / "agent_sessions").mkdir(exist_ok=True)
    subprocess.Popen(
        ["node", str(checkout / "sidecar/dist/index.js")],
        env=env,
        stdout=open(LANE / "sidecar.log", "ab"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            httpx.get(f"http://127.0.0.1:{SIDECAR_PORT}/health", timeout=2).raise_for_status()
            return
        except Exception:
            time.sleep(0.2)
    raise AssertionError("the sidecar never answered /health")


def publish_preset(client: httpx.Client, model_id: str, base_model_id: str) -> None:
    created = client.post(
        "/api/v1/models/create",
        json={"id": model_id, "name": "Handoff perf", "base_model_id": base_model_id, "meta": {}, "params": {}},
    )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    client.post(
        "/api/v1/models/model/access/update",
        json={
            "id": model_id,
            "name": "Handoff perf",
            "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}],
        },
    ).raise_for_status()
    client.get("/api/models", params={"refresh": "true"}).raise_for_status()


class TurnTimer:
    def __init__(self, base_url: str, token: str, model: str):
        self.http = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=120)
        self.model = model

    def turn(self) -> tuple[float, str]:
        amid = str(uuid.uuid4())
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": f"turn payload {uuid.uuid4().hex[:6]}"}],
            "stream": True,
            "id": amid,
            "parent_id": None,
            "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
            "session_id": f"perf-{uuid.uuid4().hex[:8]}",
            "user_message": {
                "id": str(uuid.uuid4()),
                "parentId": None,
                "childrenIds": [amid],
                "role": "user",
                "content": "turn",
                "models": [self.model],
                "timestamp": int(time.time()),
            },
        }
        t0 = time.perf_counter()
        r = self.http.post("/api/chat/completions", json=payload)
        if r.status_code >= 400:
            raise AssertionError(f"chat completion failed {r.status_code}: {r.text[:400]}")
        cid = r.json()["chat_id"]
        deadline = time.monotonic() + 60
        raw = ""
        while time.monotonic() < deadline:
            stored = self.http.get(f"/api/v1/chats/{cid}").json()["chat"]["history"]["messages"]
            message = stored.get(amid, {})
            if message.get("done"):
                raw = message.get("content") or ""
                break
            time.sleep(0.02)
        else:
            raise AssertionError(f"turn never finished: {self.model}")
        t_end = time.perf_counter()
        return round((t_end - t0) * 1000, 1), (raw or json.dumps(message, default=str)[:120])


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["ok"]]
    ms = sorted(r["ms"] for r in ok)
    return {
        "turns": len(rows),
        "ok": len(ok),
        "median_ms": round(statistics.median(ms), 1) if ms else None,
        "min_ms": ms[0] if ms else None,
        "max_ms": ms[-1] if ms else None,
    }


def main() -> None:
    mock, shutdown_mock = serve_upstream()
    mock.models = ["mock-model", "fake-thinker"]

    # shared agent sidecar first (trunk's dist); the head leg reboots it
    boot_sidecar(mock.base_url, TRUNK_BACKEND)
    log("trunk sidecar booted")

    rows_by_side: dict[str, list[dict]] = {"trunk": [], "head": []}
    with contextlib.ExitStack() as stack:
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(TRUNK_BACKEND)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{TRUNK_BACKEND}/backend"
        instance_env = {
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL,
            "OPENAI_API_BASE_URLS": mock.base_url,
            "OPENAI_API_KEYS": "sk-lane",
        }
        trunk = stack.enter_context(contextlib.contextmanager(launch)(mock, instance_env))
        log("trunk instance up")
        with trunk.client() as client:
            publish_preset(client, AGENT_MODEL, "mock-model")
        trunk_timer = TurnTimer(trunk.base_url, trunk.admin_token, AGENT_MODEL)

        # --- trunk baseline first (the payload params path, no handoff) -----
        for _ in range(TURNS_PER_SIDE_PER_ROUND):
            ms, raw = trunk_timer.turn()
            rows_by_side["trunk"].append({"ms": ms, "ok": True, "content": raw[:80]})
        log(f"TRUNK BASELINE (first {TURNS_PER_SIDE_PER_ROUND}): {json.dumps(summarize(rows_by_side['trunk']))}")

        # --- rebind the sidecar to the head checkout for the handoff leg ----
        boot_sidecar(mock.base_url, HEAD_BACKEND)
        log("head sidecar booted")
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD_BACKEND)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{HEAD_BACKEND}/backend"
        head_env = {
            **instance_env,
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL,
            "OPENAI_API_BASE_URLS": mock.base_url,
            "OPENAI_API_KEYS": "sk-lane",
            "ENABLE_FORWARD_USER_INFO_HEADERS": "true",
        }
        head = stack.enter_context(contextlib.contextmanager(launch)(mock, head_env))
        log("head instance up")
        with head.client() as client:
            publish_preset(client, AGENT_MODEL, "mock-model")
        head_timer = TurnTimer(head.base_url, head.admin_token, AGENT_MODEL)

        for round_no in range(ROUNDS):
            for _ in range(TURNS_PER_SIDE_PER_ROUND):
                ms, raw = trunk_timer.turn()
                rows_by_side["trunk"].append({"ms": ms, "ok": True, "content": raw[:80], "round": round_no})
                ms, raw = head_timer.turn()
                rows_by_side["head"].append({"ms": ms, "ok": True, "content": raw[:80], "round": round_no})
            t_med = summarize(rows_by_side["trunk"])["median_ms"]
            h_med = summarize(rows_by_side["head"])["median_ms"]
            log(f"round {round_no}: trunk={t_med}ms head={h_med}ms (median per turn)")

    trunk_rows = rows_by_side["trunk"][TURNS_PER_SIDE_PER_ROUND:]
    t_med = summarize(trunk_rows)["median_ms"]
    h_med = summarize(rows_by_side["head"])["median_ms"]
    delta = round(h_med - t_med, 1) if t_med is not None and h_med is not None else None
    report = {
        "trunk": summarize(trunk_rows),
        "head": summarize(rows_by_side["head"]),
        "trunk_baseline_first10": summarize(rows_by_side["trunk"][:TURNS_PER_SIDE_PER_ROUND]),
        "verdict": {
            "trunk_median_ms": t_med,
            "head_median_ms": h_med,
            "delta_ms": delta,
            "rule_head_may_not_exceed_trunk_by_more_than_50ms": delta is not None and delta <= RULE_MS,
        },
        "trunk_ms": [r["ms"] for r in trunk_rows],
        "head_ms": [r["ms"] for r in rows_by_side["head"]],
    }
    (OUT / "perf-probe.json").write_text(json.dumps(report, indent=2))
    log("PERF REPORT:")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
