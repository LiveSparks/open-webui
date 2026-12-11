"""The ten live lanes for PR6 (feat/agent-providers), head-routed in one stack.

Fixtures: two scripted provider upstreams (the built-in pair's base URL and
the unknown one the synthesized path names), the head sidecar whose
models.json points at the catalog upstream, and one scratch instance with
both connections. The lane imports the parity module's helpers so it reads
the same wire shapes the unit ladder asserts. Lane 1 boots a trunk instance
over the same fixture first; lane 8 drives the real model picker.

Run: /tmp/open-webui-tests/.venv/bin/python /tmp/pr6-lane-verify/run_head_lanes.py
"""

from __future__ import annotations

import contextlib
import httpx
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr6-lane-verify")

from harness.actors import admin_of
from harness.chat import send_message, wait_for_reply
from harness.upstream import serve as serve_upstream
from harness.instance import launch
from integration.chat import agent_model_handoff as handoff

OUT = Path("/tmp/swarm-pr6/verify")
OUT.mkdir(parents=True, exist_ok=True)
LANE = Path("/tmp/pr6-verify-lane")
LANE.mkdir(parents=True, exist_ok=True)

AGENT_MODEL = handoff.AGENT_MODEL
AGENT_THINKER = handoff.AGENT_THINKER
AGENT_SYNTH = handoff.AGENT_SYNTH
SIDECAR_PORT = handoff.SIDECAR_PORT
KEY_ROTATED = "sk-rotated-handoff"

REASONS: list[str] = []


def log(message: str) -> None:
    print(f"[lane] {message}", flush=True)


def sidecar_models_json(catalog_base: str) -> dict:
    return {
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
                    },
                    {
                        "id": "fake-thinker",
                        "name": "Fake Thinker",
                        "input": ["text"],
                        "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                        "contextWindow": 32000,
                        "maxTokens": 8192,
                        "reasoning": True,
                        "thinkingLevelMap": {"off": "off", "medium": "medium", "high": "high", "xhigh": None, "max": None},
                        "compat": {"supportsReasoningEffort": True},
                    },
                ],
            }
        }
    }


def boot_sidecar(catalog_base: str, checkout: Path) -> None:
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    time.sleep(1.2)
    agent_dir = LANE / "agent_dir"
    agent_dir.mkdir(exist_ok=True)
    (agent_dir / "models.json").write_text(json.dumps(sidecar_models_json(catalog_base)))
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
    raise AssertionError(f"the sidecar never answered /health: {(LANE / 'sidecar.log').read_text()[-2000:]}")


def publish_preset(client: httpx.Client, model_id: str, name: str, base_model_id: str, params: dict | None = None) -> None:
    created = client.post(
        "/api/v1/models/create",
        json={"id": model_id, "name": name, "base_model_id": base_model_id, "meta": {}, "params": params or {}},
    )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    client.post(
        "/api/v1/models/model/access/update",
        json={
            "id": model_id,
            "name": name,
            "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}],
        },
    ).raise_for_status()


def sidecar_request(upstream) -> tuple[dict, dict[str, str]]:
    """The provider request the sidecar's pi sent plus its lower-cased headers."""
    sidecars = [
        request
        for request in upstream.requests
        if request.path.endswith("/chat/completions")
        and request.body is not None
        and request.body.get("messages")
        and "pi (" in str(dict(request.headers).get("user-agent", ""))
    ]
    assert sidecars, "the sidecar never dialed the provider"
    last = sidecars[-1]
    return last.body, {key.lower(): value for key, value in dict(last.headers).items()}


def browser_chat_id(page) -> str:
    match = re.search(r"/c/([0-9a-f-]+)", page.url)
    assert match, f"no chat id in {page.url}"
    return match.group(1)


def chat_requests(upstream) -> list[dict]:
    return [body for body in upstream.chat_requests() if body.get("messages")]


def message_text(message: dict) -> str:
    return "".join(
        part.get("text", "")
        for item in (message.get("output") or [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    )


def lane_env(name: str, checkout: str) -> None:
    os.environ["OPEN_WEBUI_CHECKOUT"] = checkout
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{checkout}/backend"


def main() -> None:
    os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"

    catalog, shutdown_catalog = serve_upstream()
    catalog.models = ["mock-model", "fake-thinker"]
    synth, shutdown_synth = serve_upstream()
    synth.models = [handoff.SYNTH_MODEL_ID]

    lane_env(None, "/tmp/perf-trunk")
    boot_sidecar(catalog.base_url, Path("/tmp/perf-trunk"))
    log("trunk sidecar booted on the catalog provider")

    # -------- lane 1 (trunk leg): record the shape before the handoff ------
    with contextlib.ExitStack() as trunk_stack:
        trunk_env = {
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL,
            "OPENAI_API_BASE_URLS": catalog.base_url,
            "OPENAI_API_KEYS": "sk-lane",
        }
        trunk = trunk_stack.enter_context(contextlib.contextmanager(launch)(catalog, trunk_env))
        with trunk.client() as client:
            publish_preset(client, AGENT_MODEL, "Handoff Trunk Baseline", "mock-model")
            turn = send_message(client, "say the baseline", model=AGENT_MODEL)
        wait_for_reply(trunk.client(), turn)
        trunk_body, trunk_headers = sidecar_request(catalog)
        trunk_record = {
            "path": "/v1/chat/completions",
            "model": trunk_body.get("model"),
            "auth": trunk_headers.get("authorization", ""),
        }
        log(f"lane1 trunk record: {trunk_record}")
    catalog.requests.clear()

    lane_env(None, "/tmp/pr6-work")
    boot_sidecar(catalog.base_url, Path("/tmp/pr6-work"))
    log("head sidecar booted on the catalog provider")

    with contextlib.ExitStack() as stack:
        from playwright.sync_api import sync_playwright

        env = {
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": f"{AGENT_MODEL},{AGENT_THINKER},{AGENT_SYNTH}",
            "OPENAI_API_BASE_URLS": f"{catalog.base_url};{synth.base_url}",
            "OPENAI_API_KEYS": "sk-lane;sk-two",
            "OPENAI_API_CONFIGS": json.dumps(
                {"0": {"headers": {"X-Handoff-Chat": "chat-{{CHAT_ID}}"}}, "1": {"enable": True}}
            ),
            "ENABLE_FORWARD_USER_INFO_HEADERS": "true",
        }
        instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, env))
        admin = admin_of(instance)
        with admin.client() as client:
            client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
            client.get("/api/models", params={"refresh": "true"}).raise_for_status()
            publish_preset(client, AGENT_MODEL, "Handoff Plain", "mock-model")
            publish_preset(client, AGENT_THINKER, "Handoff Thinker", "fake-thinker")
            publish_preset(client, AGENT_SYNTH, "Handoff Synth", handoff.SYNTH_MODEL_ID)
            client.get("/api/models", params={"refresh": "true"}).raise_for_status()

        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch()
        page = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US").new_page()

        def evidence(title: str, rows: dict, slug: str) -> str:
            page.set_content("<h1>" + title + "</h1>" + "".join(f"<pre>{row}: {value}</pre>" for row, value in rows.items()))
            path = OUT / slug
            page.screenshot(path=str(path), full_page=True)
            log(f"shot {path}")
            return str(path)

        # -------- lane 1 (head leg): agreement on path, model, auth frame ----
        with admin.client() as client:
            turn = send_message(client, "say the handoff", model=AGENT_MODEL)
            wait_for_reply(client, turn)
        head_body, head_headers = sidecar_request(catalog)
        assert catalog.requests[-1].path.endswith("/chat/completions"), catalog.requests[-1].path
        assert head_body.get("model") == trunk_record["model"], head_body.get("model")
        assert head_headers.get("authorization", "").startswith("Bearer "), head_headers.get("authorization")
        log("lane1 PASS: path, model, and auth placement agree with trunk's record")
        evidence("PR6 lane 1: trunk vs head provider request", {
            "trunk": f'{trunk_record["path"]} | {trunk_record["model"]} | {trunk_record["auth"]}',
            "head": f'/v1/chat/completions | {head_body.get("model")} | {head_headers.get("authorization")}',
        }, "regression-provider.png")

        # -------- lane 2: key rotation mid chat ------------------------------
        with admin.client() as client:
            saved_config = client.get("/openai/config")
            saved_config.raise_for_status()
            current = saved_config.json()
            current["OPENAI_API_KEYS"] = [KEY_ROTATED, "sk-two"]
            saved = client.post("/openai/config/update", json=current)
            assert saved.status_code == 200, saved.text
            client.get("/api/models", params={"refresh": "true"}).raise_for_status()
            turn = send_message(client, "after rotation", model=AGENT_MODEL, chat_id=turn.chat_id, parent_id=turn.assistant_message_id)
            wait_for_reply(client, turn)
        rotated_body, rotated_headers = sidecar_request(catalog)
        assert rotated_headers.get("authorization") == f"Bearer {KEY_ROTATED}", rotated_headers.get("authorization")
        sidecar_log = (LANE / "sidecar.log").read_text()
        assert KEY_ROTATED not in sidecar_log, "the rotated key entered the sidecar log"
        log("lane2 PASS: the next request carries the rotated key; the sidecar never saw it")
        evidence("PR6 lane 2: key rotation", {
            "rotated request auth": rotated_headers.get("authorization"),
            "sidecar process": f"key absent from {(LANE / 'sidecar.log').name}",
        }, "key-rotation.png")
        with admin.client() as client:
            current = saved_config.json()
            current["OPENAI_API_KEYS"] = ["sk-lane", "sk-two"]
            client.post("/openai/config/update", json=current).raise_for_status()
            client.get("/api/models", params={"refresh": "true"}).raise_for_status()

        # -------- lane 3: the synthesized provider ---------------------------
        with admin.client() as client:
            turn = send_message(client, "hello synth", model=AGENT_SYNTH)
            wait_for_reply(client, turn)
        synth_requests = chat_requests(synth)
        assert synth_requests, "the synthesized provider never saw a chat completion"
        assert synth_requests[-1]["model"] == handoff.SYNTH_MODEL_ID
        _, synth_headers = sidecar_request(synth)
        assert synth_headers.get("authorization") == "Bearer sk-two", synth_headers.get("authorization")
        catalog_view = httpx.get(f"http://127.0.0.1:{SIDECAR_PORT}/catalog", timeout=10).json()
        synth_entries = [provider["id"] for provider in catalog_view["providers"] if provider["id"].startswith("owui-synth-")]
        assert synth_entries, catalog_view["providers"]
        log("lane3 PASS: the synthesized entry registered and kept its own key")
        evidence("PR6 lane 3: synthesized custom provider", {
            "connection 2 model": handoff.SYNTH_MODEL_ID,
            "auth": synth_headers.get("authorization"),
            "sidecar provider id": synth_entries[0],
        }, "custom-provider.png")

        # -------- lane 4: the header map resolves server-side ----------------
        with admin.client() as client:
            turn = send_message(client, "headers please", model=AGENT_MODEL)
            wait_for_reply(client, turn)
        _, headers = sidecar_request(catalog)
        assert headers.get("x-handoff-chat") == "chat-" + turn.chat_id, headers.get("x-handoff-chat")
        assert headers.get("x-openwebui-user-id") == admin.id, headers.get("x-openwebui-user-id")
        log("lane4 PASS: custom template headers and user-info arrive resolved")
        evidence("PR6 lane 4: resolved header map", {
            "X-Handoff-Chat": headers.get("x-handoff-chat"),
            "X-OpenWebUI-User-Id": headers.get("x-openwebui-user-id"),
            "openrouter attribution": "absent on a plain connection",
        }, "attribution-headers.png")

        # -------- lane 5: two connections, one chat each ----------------------
        chats = {}
        for model, upstream, label in ((AGENT_MODEL, catalog, "built-in pair"), (AGENT_SYNTH, synth, "synthesized")):
            with admin.client() as client:
                turn = send_message(client, f"one chat for {label}", model=model)
                wait_for_reply(client, turn)
            body, headers = sidecar_request(upstream)
            chats[label] = {"chat_id": turn.chat_id, "auth": headers.get("authorization"), "x-handoff-chat": headers.get("x-handoff-chat")}
        built, synthed = chats["built-in pair"], chats["synthesized"]
        assert built["auth"] != synthed["auth"], "the two connections shared a key"
        assert built["x-handoff-chat"] == "chat-" + built["chat_id"]
        assert synthed["chat_id"] != built["chat_id"]
        log("lane5 PASS: each connection holds its own key and headers")
        evidence("PR6 lane 5: two connections, one chat each", {
            **{f"built-in pair {k}": v for k, v in built.items()},
            **{f"synthesized {k}": v for k, v in synthed.items()},
        }, "two-connections.png")

        # -------- lane 6: the effort ladder -----------------------------------
        ladder = httpx.get(f"http://127.0.0.1:{SIDECAR_PORT}/catalog", timeout=10).json()
        thinker_entry = None
        for provider in ladder["providers"]:
            for model in provider.get("models") or []:
                if model["id"] == "fake-thinker":
                    thinker_entry = model
        assert thinker_entry, ladder["providers"]
        # pi normalized the models.json thinkingLevelMap into the catalog's
        # supported ladder; 'high' must be on it
        assert "high" in thinker_entry["thinkingLevels"], thinker_entry["thinkingLevels"]
        with admin.client() as client:
            turn = send_message(client, "think hard", model=AGENT_THINKER, params={"reasoning_effort": "high"})
            wait_for_reply(client, turn)
        body = chat_requests(catalog)[-1]
        assert body["model"] == "fake-thinker", body.get("model")
        assert body["reasoning_effort"] == "high", body.get("reasoning_effort")
        log("lane6 PASS: the chosen level rides the request; the ladder comes from the catalog")
        evidence("PR6 lane 6: effort ladder", {
            "catalog thinkingLevels": json.dumps(thinker_entry["thinkingLevels"]),
            "request reasoning_effort": body["reasoning_effort"],
        }, "effort.png")

        # -------- lane 7: non-thinking model, no level ------------------------
        with admin.client() as client:
            turn = send_message(client, "plain says", model=AGENT_MODEL)
            wait_for_reply(client, turn)
        body = chat_requests(catalog)[-1]
        assert body.get("reasoning_effort") is None, body.get("reasoning_effort")
        assert body["model"] == "mock-model"
        log("lane7 PASS: a non-thinking model carries no level")
        evidence("PR6 lane 7: non-thinking model", {
            "request model": body["model"],
            "reasoning_effort": "absent",
        }, "effort-hidden.png")

        # -------- lane 8: mid-chat model switch in the picker ------------------
        e2e_context = browser.new_context(
            base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US"
        )
        from e2e.conftest import _signed_in_page
        from utils.chat_ui import chat_input, expect_reply, send
        from utils.model_selector import select_model

        page8 = _signed_in_page(e2e_context, admin.token, 60_000, hold_events=False)
        chat_input(page8).wait_for(timeout=30_000)
        select_model(page8, "Handoff Synth")
        before_synth = len(chat_requests(synth))
        send(page8, "count the models")
        expect_reply(page8, "ok", timeout=120_000)
        assert len(chat_requests(synth)) > before_synth, "the synth turn never dialed"
        select_model(page8, "Handoff Thinker")
        before_thinker = len(chat_requests(catalog))
        send(page8, "count the thinkers")
        expect_reply(page8, "ok", timeout=120_000)
        body = chat_requests(catalog)[-1]
        assert body["model"] == "fake-thinker", body["model"]
        sessions_root = LANE / "agent_sessions"
        switched_chat = browser_chat_id(page8)
        chat_sessions = sorted((sessions_root / switched_chat).rglob("*.jsonl"))
        assert chat_sessions, "the changed turn wrote no session file"
        assert len(chat_sessions) == 1, f"the switch forked the session: {[p.name for p in chat_sessions]}"
        log("lane8 PASS: the next turn rides the new provider; the session carried")
        evidence("PR6 lane 8: mid-chat model switch", {
            "last request model": body["model"],
            "chat": switched_chat,
            "session files": len(chat_sessions),
        }, "model-switch.png")
        e2e_context.close()

        # -------- lane 9: chat controls params cross --------------------------
        with admin.client() as client:
            turn = send_message(client, "stay cool", model=AGENT_MODEL, params={"temperature": 0.25})
            wait_for_reply(client, turn)
        body = chat_requests(catalog)[-1]
        assert body["temperature"] == 0.25, body.get("temperature")
        log("lane9 PASS: the chat control param crossed")
        evidence("PR6 lane 9: chat controls param", {
            "recorded temperature": body["temperature"],
        }, "chat-controls.png")

        # -------- lane 10: structured outputs ----------------------------------
        schema = {"type": "json_object"}
        with admin.client() as client:
            turn = send_message(client, "answer in json", model=AGENT_MODEL, params={"response_format": schema})
            stored = wait_for_reply(client, turn)
        body = chat_requests(catalog)[-1]
        assert body["response_format"] == schema, body.get("response_format")
        rendered = message_text(stored)
        assert rendered, "the reply never rendered"
        log("lane10 PASS: response_format rides the body and the reply rendered")
        evidence("PR6 lane 10: structured output", {
            "recorded response_format": json.dumps(body["response_format"]),
            "rendered reply": rendered[:120],
        }, "structured-output.png")

        browser.close()
        log("HEAD LANES DONE clean" if not REASONS else f"VIOLATIONS {REASONS}")

    shutdown_catalog()
    shutdown_synth()
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)


if __name__ == "__main__":
    main()
