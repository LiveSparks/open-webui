"""PR4 perf probe: sidecar roundtrip per bridged tool call, trunk vs head.

The plan's probe: the parity shape issues 100 scripted tool calls interleaved
against trunk's direct Python execution (dev 391f7775f) and head's loopback
route (PR4 dd205e8ce). Both sides are the same instance profile: one scripted
provider fake (zero chunk delay, shared), one workspace tool `shout`, one
model preset over it, fresh chat per turn, tool_ids on the turn.

Each timed call is one tool-call turn: POST /api/chat/completions with a
`TOOL:` prompt until the stored assistant message is done. The fake answers
tool_calls, the tool executes (trunk: in-process Python; head: sidecar ->
loopback MCP with a fresh signed binding per turn), the fake sees the tool
result and replies `tool said: <content>`, which the assertion checks, so a
turn that skipped the tool cannot enter the sample.

Trunk's baseline is recorded first (10 turns), then rounds alternate sides.

Run: /tmp/open-webui-tests/.venv/bin/python /tmp/swarm-pr4/perf/probe.py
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

import httpx
from harness import upstream as reply_module
from harness.instance import launch
from harness.python_tools import EVERYONE_READS

TRUNK_BACKEND = "/tmp/perf-trunk/backend"
HEAD_BACKEND = "/tmp/pr4-work/backend"
FAKE_URL = "http://127.0.0.1:18948/v1"
SIDECAR_PORT = 8948
MODEL_ID = "tool-loop.test"
TURNS_PER_SIDE_PER_ROUND = 10
ROUNDS = 10  # 10 x 10 = 100 timed turns per side, plus the 10-turn trunk baseline
SHOUT_TOOL = """
class Tools:
    def shout(self, text: str) -> str:
        \"\"\"Shout the text back.\"\"\"
        return text.upper()
"""

OUT = Path("/tmp/swarm-pr4/perf")


FAKE_PORT = 18948


def fake_listener_is_ours() -> bool:
    """The pid listening on the fake port runs our renamed fake script.

    Other lanes on this box pkill `[o]penai_fake` before their boots, which
    kills any process whose cmdline says openai_fake; the renamed script and
    this check keep our provider ours for the whole run.
    """
    out = subprocess.run(["fuser", f"{FAKE_PORT}/tcp"], capture_output=True, text=True).stdout.split()
    for pid in out:
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace")
        except OSError:
            continue
        if "pr4_scripted_fake" in cmdline:
            return True
    return False


def boot_stack() -> None:
    """Own the provider stack: sidecar + stock fake via the boot recipe, then
    swap in the zero-delay fake on the same port with the request log on.
    Kills stay inside this band (8948/18948); no repo-wide pkill, other
    lanes run their own fakes."""
    import subprocess

    def kill_and_wait(port: str) -> None:
        subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if not subprocess.run(["fuser", f"{port}/tcp"], capture_output=True).returncode == 0:
                return
            time.sleep(0.2)
        raise AssertionError(f"port {port} never freed")

    kill_and_wait("8948")
    kill_and_wait(str(FAKE_PORT))
    subprocess.run(
        ["bash", "/tmp/open-webui-tests/agent_sidecar/boot_sidecar.sh", "start", "/tmp/pr4-work", "8948"],
        check=True,
        env={**os.environ, "AGENT_SIDECAR_LANE_DIR": "/tmp/swarm-pr4/perf/lane"},
    )
    kill_and_wait(str(FAKE_PORT))
    (OUT / "fake-requests.jsonl").unlink(missing_ok=True)
    log = open(OUT / "fake-fast.log", "ab")
    subprocess.Popen(
        [sys.executable, str(OUT / "pr4_scripted_fake.py"), "--port", str(FAKE_PORT)],
        stdout=log, stderr=subprocess.STDOUT,
        env={**os.environ, "OPENAI_FAKE_LOG": str(OUT / "fake-requests.jsonl")},
        start_new_session=True,
    )
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if fake_listener_is_ours():
            return
        time.sleep(0.2)
    raise AssertionError("the pr4 scripted fake never took the port")


def wait_port(port: int, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with httpx.Client(timeout=2) as c:
                if c.get(f"http://127.0.0.1:{port}/v1/models").status_code == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise AssertionError(f"port {port} never came up")


def publish_preset(client: httpx.Client) -> None:
    created = client.post(
        "/api/v1/models/create",
        json={"id": MODEL_ID, "name": "Tool Loop Test", "base_model_id": "fake-model",
              "meta": {}, "params": {}},
    )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    client.post(
        "/api/v1/models/model/access/update",
        json={"id": MODEL_ID, "name": "Tool Loop Test",
              "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}]},
    )
    client.get("/api/models", params={"refresh": "true"}).raise_for_status()
    listed = client.get("/api/models").json()
    models = listed.get("data") if isinstance(listed, dict) else listed
    print("registry:", [m.get("id") for m in models], flush=True)


def create_tool(client: httpx.Client) -> str:
    tool_id = f"tool_{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/v1/tools/create",
        json={"id": tool_id, "name": "Perf shout", "content": SHOUT_TOOL,
              "meta": {"description": "Perf shout"}, "access_grants": [EVERYONE_READS]},
    )
    assert created.status_code == 200, created.text
    return tool_id


class TurnTimer:
    def __init__(self, base_url: str, token: str):
        self.http = httpx.Client(base_url=base_url,
                                 headers={"Authorization": f"Bearer {token}"}, timeout=120)

    def tool_turn(self, prompt: str, tool_id: str) -> dict:
        amid = str(uuid.uuid4())
        payload = {
            "model": MODEL_ID,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "id": amid,
            "parent_id": None,
            "tool_ids": [tool_id],
            "background_tasks": {"title_generation": False, "tags_generation": False,
                                 "follow_up_generation": False},
            "session_id": f"perf-{uuid.uuid4().hex[:8]}",
            "user_message": {"id": str(uuid.uuid4()), "parentId": None, "childrenIds": [amid],
                             "role": "user", "content": prompt, "models": [MODEL_ID],
                             "timestamp": int(time.time())},
        }
        t0 = time.perf_counter()
        r = self.http.post("/api/chat/completions", json=payload)
        post_s = time.perf_counter() - t0
        if r.status_code >= 400:
            raise AssertionError(f"chat completion failed {r.status_code}: {r.text[:500]}")
        chat_id = r.json()["chat_id"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            stored = self.http.get(f"/api/v1/chats/{chat_id}").json()["chat"]["history"]["messages"]
            message = stored.get(amid, {})
            if message.get("done"):
                break
            time.sleep(0.02)
        else:
            raise AssertionError(f"turn never finished: {prompt}")
        t_end = time.perf_counter()
        content = message.get("content") or ""
        if "AHOY" not in content and "AHOY" not in json.dumps(message)[:2000]:
            print("STORED MESSAGE SAMPLE:", json.dumps(message, default=str)[:1500], flush=True)
        return {
            "ms": round((t_end - t0) * 1000, 1),
            "post_ms": round(post_s * 1000, 1),
            "ok": "AHOY" in content or "AHOY" in json.dumps(message)[:4000],
            "content": content[:200] or json.dumps(message, default=str)[:200],
        }


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["ok"]]
    ms = sorted(r["ms"] for r in ok)
    return {
        "turns": len(rows),
        "ok": len(ok),
        "failed": [r["content"] for r in rows if not r["ok"]][:3],
        "median_ms": round(statistics.median(ms), 1) if ms else None,
        "p10_ms": round(ms[len(ms) // 10], 1) if len(ms) >= 10 else None,
        "p90_ms": round(ms[(len(ms) * 9) // 10], 1) if len(ms) >= 10 else None,
        "min_ms": ms[0] if ms else None,
        "max_ms": ms[-1] if ms else None,
    }


def main() -> None:
    boot_stack()
    rows_by_side: dict[str, list[dict]] = {"trunk": [], "head": []}

    with contextlib.ExitStack() as stack:
        upstream, shutdown = reply_module.serve()
        stack.callback(shutdown)

        instance_env = {
            "OPENAI_API_BASE_URLS": FAKE_URL,
            "OPENAI_API_KEYS": "probe",
        }
        os.environ["OPEN_WEBUI_CHECKOUT"] = "/tmp/perf-trunk"
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = TRUNK_BACKEND
        trunk = stack.enter_context(contextlib.contextmanager(launch)(upstream, instance_env))
        with trunk.client() as client:
            publish_preset(client)
        trunk_client = trunk.client()
        trunk_tool = create_tool(trunk_client)
        trunk_client.close()
        trunk_timer = TurnTimer(trunk.base_url, trunk.admin_token)

        os.environ["OPEN_WEBUI_CHECKOUT"] = "/tmp/pr4-work"
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = HEAD_BACKEND
        head = stack.enter_context(contextlib.contextmanager(launch)(upstream, {
            **instance_env,
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": MODEL_ID,
        }))
        with head.client() as client:
            publish_preset(client)
        head_client = head.client()
        head_tool = create_tool(head_client)
        head_client.close()
        head_timer = TurnTimer(head.base_url, head.admin_token)

        # --- trunk baseline first, per the plan ---
        baseline_rows = []
        for n in range(TURNS_PER_SIDE_PER_ROUND):
            row = trunk_timer.tool_turn(f'TOOL: shout :: {{"text": "ahoy base{n}"}}', trunk_tool)
            baseline_rows.append(row)
        rows_by_side["trunk"].extend(baseline_rows)
        print("TRUNK BASELINE (first 10):", json.dumps(summarize(baseline_rows)), flush=True)

        # --- interleaved rounds: trunk then head, ten turns each ---
        for round_no in range(ROUNDS):
            if not fake_listener_is_ours():
                raise AssertionError("the pr4 scripted fake died mid-run; discard and rerun")
            for side, timer, tool, name in (
                ("trunk", trunk_timer, trunk_tool, "shout"),
                ("head", head_timer, head_tool, "mcp__owui__shout"),
            ):
                for t in range(TURNS_PER_SIDE_PER_ROUND):
                    n = round_no * TURNS_PER_SIDE_PER_ROUND + t
                    row = timer.tool_turn(f'TOOL: {name} :: {{"text": "ahoy {n}"}}', tool)
                    row["round"], row["n"] = round_no, n
                    rows_by_side[side].append(row)
            t_med = summarize(rows_by_side["trunk"])["median_ms"]
            h_med = summarize(rows_by_side["head"])["median_ms"]
            print(f"round {round_no}: trunk={t_med}ms head={h_med}ms (median per call)", flush=True)

    trunk_rows = rows_by_side["trunk"][TURNS_PER_SIDE_PER_ROUND:]
    report = {
        "trunk": summarize(trunk_rows),
        "head": summarize(rows_by_side["head"]),
        "trunk_baseline_first10": summarize(rows_by_side["trunk"][:TURNS_PER_SIDE_PER_ROUND]),
        "trunk_all_rounds_ms": [r["ms"] for r in trunk_rows],
        "head_all_rounds_ms": [r["ms"] for r in rows_by_side["head"]],
    }
    t_med = report["trunk"]["median_ms"]
    h_med = report["head"]["median_ms"]
    delta = round(h_med - t_med, 1) if t_med is not None and h_med is not None else None
    report["verdict"] = {
        "trunk_median_ms": t_med,
        "head_median_ms": h_med,
        "delta_ms": delta,
        "rule_head_may_not_exceed_trunk_by_more_than_100ms": delta is not None and delta <= 100.0,
    }
    (OUT / "perf-probe.json").write_text(json.dumps(report, indent=2))
    print("PERF REPORT:")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
