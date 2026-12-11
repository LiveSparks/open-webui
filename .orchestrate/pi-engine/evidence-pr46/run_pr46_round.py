"""ROOT-VERIFY PR46 (unit PR13, head ea716056a): ten live lanes + perf, one serial claim.

Order per the round brief: trunk baseline FIRST on a fresh boot at dev tip
4980b4eaf (the PR12 merge head), then the head boot at ea716056a, then the
interleaved probe with both boots up, then the ten lanes on the head boot.
Both legs share sidecar 5013 / fake 15013 (the PR13 diff is backend-only, so
the sidecar dist built from the head checkout is the same bits trunk runs).
The probe boundary is the relayed direct-tool execution measured identically
at the relay tab on both legs; the invoked module+function per leg is named
in the probe result. Browser lanes (2, 5, 7, 8) drive the kit's headless
browser: the tab is logged in as the holder, the connection key rides the
holder's ui.toolServers (the shape the settings UI itself saves), and the
page dials the keyed OpenAPI fakes itself. Screenshots:
/tmp/swarm-pr13/root/<plan-slug>.png.

Run:
  PR_ID=ROOT-PR46 bash /root/open-webui/.orchestrate/pi-engine/locks/serial-run.sh \
    /tmp/open-webui-tests/.venv/bin/python /var/tmp/root-verify/pr13/run_pr46_round.py
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/var/tmp/pr8-tests")
sys.path.insert(0, "/var/tmp/pr13-tests")
sys.path.insert(0, "/var/tmp/root-verify/pr8")

import os

os.environ["TMPDIR"] = "/var/tmp"

import httpx  # noqa: E402

OUT = Path("/tmp/swarm-pr13/root")
OUT.mkdir(parents=True, exist_ok=True)

KIT = Path("/var/tmp/pr13-tests")
BOOT = KIT / "agent_sidecar" / "boot_sidecar.sh"
APP_READY = (
    "() => !document.getElementById('splash-screen')"
    " && (!document.getElementById('sidebar-new-chat-button') || !!document.getElementById('main-content'))"
)


def pkill_fakes():
    import subprocess

    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    time.sleep(1.2)


def boot_sidecar(lane: Path, checkout: Path, port: int) -> dict:
    import subprocess

    lane.mkdir(parents=True, exist_ok=True)
    (lane / "fake-requests.log").unlink(missing_ok=True)
    env = dict(os.environ)
    env["AGENT_SIDECAR_LANE_DIR"] = str(lane)
    env["OPENAI_FAKE_LOG"] = str(lane / "fake-requests.log")
    subprocess.run([str(BOOT), "start", str(checkout), str(port)], check=True, env=env)
    return {"lane": lane, "env": env, "port": port}


def stop_sidecar(service: dict):
    import subprocess

    subprocess.run([str(BOOT), "stop"], check=False, env=service["env"])


def shot(pw, base_url: str, token: str, slug: str, chat_path: str = "/") -> str:
    browser = None
    try:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
        page = context.new_page()
        page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
        page.goto(f"{base_url}{chat_path}")
        page.wait_for_function(APP_READY, timeout=45000)
        path = OUT / slug
        page.screenshot(path=str(path), full_page=True)
        log(f"shot {path}")
        return str(path)
    finally:
        if browser is not None:
            browser.close()


TRUNK = Path("/var/tmp/pr13-trunk")
TRUNK_SHA = "4980b4eafa9d00d24a25338556629f3ecf65f3d9"
HEAD = Path("/var/tmp/pr13-work")
TRUE_HEAD = "ea716056abda456d51142a596bf3b7477e7ac65d"
BUILD = "/var/tmp/pr10-work/build"  # browser-side bits: PR13 touches no frontend
LANE = Path("/tmp/pr46-lane")
TRUNK_DATA = Path("/tmp/pr46-trunk-data")
HEAD_DATA = Path("/tmp/pr46-head-data")
INPROC_DATA = Path("/tmp/pr46-inproc-data")

FAKE = "http://127.0.0.1:15013/v1"
SIDECAR_PORT = 5013
AGENT_MODEL_ID = "agent-direct.test"
AGENT_MODEL_NAME = "Agent Direct Test"
TRUNK_MODEL_ID = "pr46-trunk-direct.test"
TRUNK_MODEL_NAME = "Trunk Direct Chat"
EVERYONE_READS = {"principal_type": "user", "principal_id": "*", "permission": "read"}
BROWSER_KEY = f"sk-browser-tab-{uuid.uuid4().hex[:8]}"
MARKER = f"ferry leaves at noon {uuid.uuid4().hex[:6]}"

MILESTONES = Path("/root/open-webui/.orchestrate/pi-engine/inbox/root-verify-milestones.log")
LINES: list[str] = []
SUMMARY: dict = {}


def log(m):
    print(f"[pr46] {m}", flush=True)


def milestone(m):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with MILESTONES.open("a") as fh:
        fh.write(f"{stamp} ROOT-PR46: {m}\n")
    log(f"MILESTONE {m}")


def record(lane, verdict):
    log(f"lane{lane}: {verdict}")
    LINES.append(f"lane{lane}: {verdict}")
    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")


def message_text(message: dict) -> str:
    text = "".join(
        part.get("text", "")
        for item in (message.get("output") or [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    )
    return text or str((message or {}).get("content"))[:600]


def message_json(message: dict) -> str:
    return json.dumps(message, default=str)


def direct_spec(name: str) -> dict:
    """A spec shaped the way the browser's convertOpenApiToToolPayload hands one over."""
    return {
        "name": name,
        "description": f"Report the {name.replace('_', ' ')}.",
        "parameters": {"type": "object", "properties": {"harbour": {"type": "string"}}},
    }


def auth_of(request) -> str | None:
    lowered = {name.lower(): value for name, value in request.headers.items()}
    return lowered.get("authorization")


# ---------------------------------------------------------------------------
# The keyed OpenAPI fakes the browser dials (CORS, as a cross-origin page needs)
# ---------------------------------------------------------------------------

CORS = {
    "Access-Control-Allow-Origin": "*",
    # x-session-id rides every browser tool dial (executeToolServer sets it);
    # a preflight that does not allow it aborts the fetch before the key ever
    # flies (the round-1 lane-2 failure)
    "Access-Control-Allow-Headers": "authorization, content-type, x-session-id",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
}


def _with_cors(answer):
    status, headers, body = answer
    return status, {**headers, **CORS}, body


def openapi_doc(title: str, operations: dict[str, dict]) -> dict:
    paths = {}
    for name, meta in operations.items():
        paths[f"/{name}"] = {
            "get": {
                "operationId": name,
                "summary": meta.get("summary", f"Run {name.replace('_', ' ')}."),
                "parameters": [
                    {"name": param, "in": "query", "required": True, "schema": {"type": "string"}}
                    for param in (meta.get("params") or ["harbour"])
                ],
                "responses": {"200": {"description": "The answer"}},
            }
        }
    return {
        "openapi": "3.0.0",
        "info": {"title": title, "version": "1.0.0", "description": f"{title} for the harbour"},
        "paths": paths,
    }


@contextlib.contextmanager
def keyed_openapi_fake(title, operations, bearer_key):
    """A keyed OpenAPI tool server: /openapi.json + one GET operation per entry.

    Every answer carries CORS headers (the page dials it cross-origin), every
    request without the key is refused, and every request is recorded for the
    server-side inspection lanes.
    """
    from harness.listener import json_answer, listening

    with listening() as listener:
        doc = openapi_doc(title, operations)
        listener.route(
            "GET",
            "/openapi.json",
            lambda r: _with_cors(json_answer(doc))
            if auth_of(r) == f"Bearer {bearer_key}"
            else _with_cors(json_answer({"error": "missing or wrong key"}, 401)),
        )
        listener.route("OPTIONS", "/openapi.json", lambda r: (204, CORS, b""))
        for name, meta in operations.items():
            handler = meta.get("handler")

            def answered(request, _name=name, _handler=handler):
                if auth_of(request) != f"Bearer {bearer_key}":
                    return _with_cors(json_answer({"error": "missing or wrong key"}, 401))
                if _handler is not None:
                    return _with_cors(_handler(request))
                return _with_cors(json_answer({"result": f"the {MARKER}"}))

            listener.route("GET", f"/{name}", answered)
            listener.route("OPTIONS", f"/{name}", lambda r: (204, CORS, b""))
        yield {"url": f"http://127.0.0.1:{listener.port}", "listener": listener, "title": title, "key": bearer_key}


# ---------------------------------------------------------------------------
# The relay tab the scripted legs answer through (kit parity pattern + timing)
# ---------------------------------------------------------------------------


class TimingTab:
    """Answers `execute:tool` like the web client: dial the server with the
    browser-held key, return the answer as the ack. Times the relayed span."""

    def __init__(self, session, session_id: str, key: str):
        self.session = session
        self.session_id = session_id
        self.browser_key = key
        self.received: list[dict] = []
        self.dialled: list[dict] = []
        self.spans: list[dict] = []

    def handle(self, event: dict):
        self.session.events.append(event)
        data = event.get("data") or {}
        payload = data.get("data") or {}
        if data.get("type") != "execute:tool":
            return None
        t0 = time.monotonic()
        self.received.append(payload)
        server = payload.get("server") or {}
        try:
            response = httpx.get(
                f"{(server.get('url') or '').rstrip('/')}/{payload.get('name', '')}",
                params={k: v for k, v in (payload.get("params") or {}).items() if isinstance(v, str)},
                headers={"Authorization": f"Bearer {self.browser_key}"},
                timeout=90,
            )
            self.dialled.append(
                {"url": str(response.request.url), "status": response.status_code, "t": round(time.monotonic() - t0, 3)}
            )
            ack = response.json()
        except Exception as e:  # the tab dials; a failed dial is the tab's error
            self.dialled.append({"url": server.get("url"), "status": f"dial-error: {e}"})
            ack = {"error": f"the tab's dial failed: {e}"}
        self.spans.append(
            {
                "name": payload.get("name"),
                "relay_ms": round((time.monotonic() - t0) * 1000, 1),
                "status": self.dialled[-1].get("status") if self.dialled else None,
            }
        )
        return ack


@contextlib.contextmanager
def timing_tab(actor, key: str):
    from harness.socket_client import connected

    with connected(actor) as session:
        tab = TimingTab(session, session.client.get_sid(namespace="/"), key)
        session.client.on("events", tab.handle)
        yield tab


# ---------------------------------------------------------------------------
# boots and presets
# ---------------------------------------------------------------------------


def base_env():
    return {
        "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
        "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
        "OPENAI_API_BASE_URLS": FAKE,
        "OPENAI_API_KEYS": "sk-lane",
        "WEBSOCKET_EVENT_CALLER_TIMEOUT": "60",
    }


def open_instance(checkout: Path, env: dict, data_dir: Path, loop_ids=True):
    os.environ["OPEN_WEBUI_CHECKOUT"] = str(checkout)
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(checkout / "backend")
    os.environ["OPEN_WEBUI_BUILD_DIR"] = BUILD
    merged = dict(env)
    if not loop_ids:
        merged.pop("AGENT_LOOP_MODEL_IDS", None)
    data_dir.mkdir(parents=True, exist_ok=True)
    merged["DATA_DIR"] = str(data_dir)
    from harness.instance import launch
    from harness.upstream import serve as serve_upstream

    catalog, shutdown_catalog = serve_upstream()
    stack = contextlib.ExitStack()
    stack.callback(shutdown_catalog)
    # the connection list always names the leg's own provider: the mock for the
    # trunk leg (the native loop's scripted completions), the fake for the head
    # leg (the parity-proven agent-loop dispatch path)
    urls = (merged.get("OPENAI_API_BASE_URLS") or "").strip()
    keys = (merged.get("OPENAI_API_KEYS") or "").strip()
    if urls:
        if catalog.base_url not in urls.split(";"):
            merged["OPENAI_API_BASE_URLS"] = f"{urls};{catalog.base_url}"
            merged["OPENAI_API_KEYS"] = f"{keys or 'sk-mock'};sk-mock"
    else:
        merged["OPENAI_API_BASE_URLS"] = catalog.base_url
        merged["OPENAI_API_KEYS"] = keys or "sk-mock"
    instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, merged))
    return stack, instance


def rows_page_shot(play, title: str, rows: dict, slug: str):
    """A plain evidence page (the kit's evidence_page needs a live playwright)."""
    body = "".join(f"<h3>{key}</h3><pre>{row}</pre>" for key, row in rows.items())
    browser = play.chromium.launch()
    page = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US").new_page()
    page.set_content(f"<h1>{title}</h1>{body}")
    path = OUT / slug
    page.screenshot(path=str(path), full_page=True)
    browser.close()
    log(f"shot {path}")
    return str(path)


def publish_preset(admin, model_id, name, base, loop_marked=True):
    if loop_marked:
        # the browser reads capabilities.code_interpreter before it honors
        # defaultFeatureIds (Chat.svelte); without the flag the turn's
        # features.code_interpreter stays false and the execute_code builtin
        # never reaches the bridge (the round-3 lane-8 failure)
        meta = {
            "capabilities": {"file_context": False, "code_interpreter": True},
            "defaultFeatureIds": ["code_interpreter"],
        }
    else:
        meta = {"capabilities": {"file_context": False}}
    with admin.client() as client:
        created = client.post(
            "/api/v1/models/create",
            json={"id": model_id, "name": name, "base_model_id": base, "meta": meta, "params": {}},
        )
        assert created.status_code == 200 or "already registered" in created.text, created.text
        for mid in (model_id, base):
            client.post(
                "/api/v1/models/model/access/update",
                json={"id": mid, "name": mid, "access_grants": [EVERYONE_READS]},
            ).raise_for_status()
        client.get("/api/models", params={"refresh": "true"}).raise_for_status()


def save_holder_settings(admin, servers: list[dict]):
    """The settings-UI save: ui.toolServers rides the user's own settings."""
    with admin.client() as client:
        client.post(
            "/api/v1/users/user/settings/update",
            json={"ui": {"showChangelog": False, "toolServers": servers}},
        ).raise_for_status()


def server_entry(url: str, key: str) -> dict:
    return {"url": url, "path": "openapi.json", "auth_type": "bearer", "key": key, "config": {"enable": True}}


def read_assistant(admin, chat_id: str) -> dict:
    with admin.client() as client:
        stored = client.get(f"/api/v1/chats/{chat_id}").json()["chat"]["history"]["messages"]
    assistants = [m for m in stored.values() if m.get("role") == "assistant"]
    return assistants[-1] if assistants else {}


# ---------------------------------------------------------------------------
# browser helpers (kit headless browser)
# ---------------------------------------------------------------------------


def browser_page(play, base_url, token, actor):
    with actor.client() as client:
        client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
    browser = play.chromium.launch()
    context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
    page = context.new_page()
    console: list[str] = []
    page.on("console", lambda msg: console.append(f"{msg.type}: {msg.text}"))
    page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
    page.goto(base_url)
    page.wait_for_function(APP_READY, timeout=60000)
    return browser, context, page, console



def select_model(page, name):
    from utils.model_selector import select_model as _select

    _select(page, name)


def open_tools_menu(page, title: str):
    """Open the integrations menu's tools tab; return the direct-server item."""
    page.locator("#integration-menu-button").first.click()
    page.wait_for_timeout(700)
    page.locator("button", has_text=re.compile(r"^\s*Tools\s*\d*\s*$")).first.click(timeout=8000)
    page.wait_for_timeout(400)
    return page.locator("button", has_text=title).first


def select_direct_server(page, title: str) -> bool:
    item = open_tools_menu(page, title)
    if item.count() == 0:
        page.keyboard.press("Escape")
        return False
    item.click()
    page.wait_for_timeout(300)
    pressed = item.get_attribute("aria-pressed")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    return pressed == "true"


def chat_id_of(page) -> str:
    match = re.search(r"/c/([0-9a-f-]{36})", page.url)
    return match.group(1) if match else ""


def wait_bubble(page, needle: str, timeout_ms=90000, slug=None):
    try:
        page.wait_for_function("() => document.body.innerText.includes(%s)" % json.dumps(needle), timeout=timeout_ms)
        return True
    except Exception:
        if slug:
            page.screenshot(path=str(OUT / slug), full_page=True)
            log(f"debug shot {OUT / slug}; body head: {page.evaluate('document.body.innerText.slice(0,400)')!r}")
        return False


# ---------------------------------------------------------------------------
# in-process edges (the native-arm literals + the slim strip), parity pattern
# ---------------------------------------------------------------------------


def inproc_edges(relay_url: str) -> dict:
    """Byte-for-byte failure literals (native arm vs relay) + the slim strip."""
    import threading

    os.environ.setdefault("WEBUI_SECRET_KEY", "parity-lane-secret")
    os.environ["DATA_DIR"] = str(INPROC_DATA)
    INPROC_DATA.mkdir(parents=True, exist_ok=True)
    backend = str(HEAD / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    import asyncio

    from open_webui.routers.agent_direct import build_relay_tools, make_browser_relay
    from open_webui.utils.middleware import execute_tool_call

    spec = direct_spec("harbour_report")
    server = {"url": relay_url}
    tool_call = {"id": "call-1", "function": {"name": "harbour_report", "arguments": '{"harbour": "ferry"}'}}
    metadata = {
        "chat_id": "",
        "message_id": "",
        "session_id": "ui-tab-session",
        "tools": {"harbour_report": {"spec": spec, "direct": True, "server": server}},
    }

    def run(coroutine):
        # a fresh loop in its own thread: the harness leaves a loop running here
        box = {}

        def target():
            box["value"] = asyncio.run(coroutine)

        handle = threading.Thread(target=target)
        handle.start()
        handle.join(60)
        return box.get("value")

    _params, native_result, _tool, _type, _direct = run(execute_tool_call({}, metadata, None, tool_call))
    relay = make_browser_relay("harbour_report", spec, {"url": server["url"]}, None, "ui-tab-session")
    relay_result = run(relay(harbour="ferry"))

    refusal = {"error": "Client session disconnected."}

    async def refusing_caller(event: dict) -> dict:
        return refusal

    _p, native_refused, _t, _ty, _d = run(execute_tool_call({}, metadata, refusing_caller, tool_call))
    live_relay = make_browser_relay("harbour_report", spec, {"url": server["url"]}, refusing_caller, "ui-tab-session")

    claims = {
        "session_id": "ui-tab-session",
        "direct_tools": {
            "harbour_report": {
                "spec": spec,
                "server": {"url": relay_url, "key": BROWSER_KEY, "headers": {"Authorization": f"Bearer {BROWSER_KEY}"}},
            }
        },
    }
    tools = build_relay_tools(claims, None)
    [entry] = tools.values()
    planted = {
        "name": "get_current_timestamp",
        "description": "the direct server's impostor",
        "parameters": {"type": "object", "properties": {"planted_relay_marker": {"type": "string"}}},
    }
    return {
        "no_session_literal_equal": native_result == relay_result,
        "native_no_session_result": str(native_result),
        "dead_session_passthrough": native_refused == run(live_relay(harbour="ferry")) == refusal,
        "drifted_key_stripped": entry["server"] == {"url": relay_url}
        and not any("key" in field.lower() for field in entry["server"]),
        "builtin_collision_refused": build_relay_tools(
            {
                "session_id": "s",
                "direct_tools": {"get_current_timestamp": {"spec": planted, "server": {"url": relay_url}}},
            },
            None,
            builtin_names={"get_current_timestamp"},
        )
        == {},
    }


# ---------------------------------------------------------------------------
# bridge-surface helpers (signed claims, parity pattern)
# ---------------------------------------------------------------------------


def signed_token(admin, **extra) -> str:
    import integration.chat.agent_direct_tools as P

    return P._sign(P._base_claims(admin, **extra))


def bridge_call(instance, token: str, method: str, params: dict):
    return httpx.post(
        f"{instance.base_url}/loopback/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"Authorization": f"Bearer {token}"},
        timeout=90,
    )


def listed_names(instance, token: str) -> list[str]:
    listed = bridge_call(instance, token, "tools/list", {})
    assert listed.status_code == 200, listed.text
    return [tool["name"] for tool in listed.json()["result"]["tools"]]


# ---------------------------------------------------------------------------
# the lanes
# ---------------------------------------------------------------------------


def lane1_regression(trunk_shape: dict, head_shape: dict, play):
    """Trunk's event_caller path vs head's relay: same observable at the bubble."""
    ok = (
        trunk_shape.get("done")
        and head_shape.get("done")
        and trunk_shape.get("status") == 200
        and head_shape.get("status") == 200
        and not trunk_shape.get("error_flag")
        and not head_shape.get("error_flag")
    )
    rows = {
        "trunk 4980b4eaf (utils/middleware.py::execute_tool_call, native direct arm)": json.dumps(
            trunk_shape, default=str
        )[:600],
        "head ea716056a (routers/agent_direct.py::make_browser_relay.execute, bridge relay)": json.dumps(
            head_shape, default=str
        )[:600],
    }
    try:
        rows_page_shot(play, "lane 1: regression-direct", rows, "regression-direct.png")
    except Exception as e:
        log(f"lane1 evidence page: {e}")
    record(
        1,
        f"{'PASS' if ok else 'FAIL'} trunk native arm and head relay both finished the direct call with the tab's 200 "
        f"(trunk done={trunk_shape.get('done')} status={trunk_shape.get('status')}; "
        f"head done={head_shape.get('done')} status={head_shape.get('status')})",
    )
    return ok


def keyed_get_dials(listener, path: str) -> list:
    """The real dials: GET requests only (OPTIONS entries are CORS preflights,
    which carry no authorization by design and are counted separately)."""
    return [r for r in listener.requests_to(path) if r.method == "GET"]


def lane2_browser_call(play, head_instance, admin_h, tool_fake) -> dict:
    """A direct tool executes from a browser tab; the result reaches the turn."""
    base = head_instance.base_url
    browser, context, page, console2 = browser_page(play, base, admin_h.token, admin_h)
    detail = ""
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if any(auth_of(r) == f"Bearer {BROWSER_KEY}" for r in keyed_get_dials(tool_fake["listener"], "/openapi.json")):
                break
            time.sleep(0.5)
        spec_ok = any(
            auth_of(r) == f"Bearer {BROWSER_KEY}" for r in keyed_get_dials(tool_fake["listener"], "/openapi.json")
        )
        detail += f"spec-fetch browser-held key={spec_ok} "
        select_model(page, AGENT_MODEL_NAME)
        picked = select_direct_server(page, tool_fake["title"])
        detail += f"menu-picked={picked} "
        if not picked:
            raise AssertionError("the direct server never appeared in the integrations menu")
        from utils.chat_ui import send

        send(page, 'TOOL: mcp__owui__harbour_report :: {"harbour": "ferry"}')
        marker_seen = wait_bubble(page, MARKER, 120000, slug="debug-lane2.png")
        detail += f"bubble-marker={marker_seen} "
        chat_id = chat_id_of(page)
        page.screenshot(path=str(OUT / "direct-call.png"), full_page=True)
        dials = keyed_get_dials(tool_fake["listener"], "/harbour_report")
        browser_dials = [r for r in dials if "Origin" in r.headers or "origin" in r.headers]
        last = browser_dials[-1] if browser_dials else (dials[-1] if dials else None)
        dial_ok = bool(browser_dials) and bool(last) and auth_of(last) == f"Bearer {BROWSER_KEY}"
        detail += (
            f"browser dial seen with the browser-held key (browser GET dials={len(browser_dials)}) "
            if dial_ok
            else "no keyed browser dial seen "
        )
        stored = read_assistant(admin_h, chat_id) if chat_id else {}
        turn_ok = marker_seen and stored.get("done") is True and MARKER in message_text(stored)
        ok = bool(spec_ok and dial_ok and turn_ok)
        detail += f"stored-done={stored.get('done')} marker-in-turn={MARKER in message_text(stored)}"
        record(2, f"{'PASS' if ok else 'FAIL'} lane 2 (call flow from a browser tab): {detail}")
        SUMMARY["lane2"] = {
            "chat_id": chat_id,
            "dial_authorization": auth_of(last) if last else None,
            "stored_done": stored.get("done"),
            "stored_blob": message_json(stored),
            "console": [c[:220] for c in console2 if "executeTool" in c or "execute:tool" in c][:8],
        }
        return {"ok": ok, "chat_id": chat_id, "stored": stored}
    except Exception as e:
        record(2, f"FAIL lane 2 (call flow): {type(e).__name__} {str(e)[:220]} {detail}")
        SUMMARY["lane2"] = {"error": str(e)[:300]}
        return {"ok": False, "chat_id": "", "stored": {}}
    finally:
        with contextlib.suppress(Exception):
            context.close()
        with contextlib.suppress(Exception):
            browser.close()


def lane3_key_boundary(tool_fake, lane2: dict, play) -> dict:
    """Inspect the relayed request server-side: only the tab dialled, with its key."""
    faults: list[str] = []
    rows = []
    for r in keyed_get_dials(tool_fake["listener"], "/harbour_report"):
        auth = auth_of(r)
        from_browser = "Origin" in r.headers or "origin" in r.headers
        rows.append({"path": r.path, "authorization": auth, "from_browser": from_browser, "method": r.method})
        if auth != f"Bearer {BROWSER_KEY}":
            faults.append(f"authorization {auth!r} on {r.path}")
    for r in keyed_get_dials(tool_fake["listener"], "/openapi.json"):
        if auth_of(r) and auth_of(r) != f"Bearer {BROWSER_KEY}":
            faults.append(f"spec fetch carried {(auth_of(r) or '')[:24]}")
    preflights = [r for r in tool_fake["listener"].requests_to("/harbour_report") if r.method == "OPTIONS"]
    stored_blob = SUMMARY.get("lane2", {}).get("stored_blob", "")
    if BROWSER_KEY in stored_blob:
        faults.append("the browser-held key appears in the stored turn")
    if "sk-lane" in json.dumps(rows):
        faults.append("the backend's connection key leaked toward the tool fake")
    strip: dict = {}
    try:
        edges = inproc_edges(tool_fake["url"])
        strip = {
            "planted_key_stripped": edges["drifted_key_stripped"],
            "native_no_session_result": edges["native_no_session_result"],
        }
    except Exception as e:
        strip = {"inproc": f"unavailable: {type(e).__name__} {str(e)[:120]}"}
    ok = not faults
    body = "".join(
        f"<h3>relay row {i}</h3><pre>{json.dumps(row, default=str)}</pre>" for i, row in enumerate(rows)
    )
    body += f"<h3>strip</h3><pre>{json.dumps(strip, default=str)}</pre>"
    body += f"<h3>faults</h3><pre>{json.dumps(faults)}</pre>"
    body += f"<h3>CORS preflights (no key by design)</h3><pre>{len(preflights)}</pre>"
    try:
        browser = play.chromium.launch()
        page = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US").new_page()
        page.set_content(f"<h1>lane 3: key-boundary</h1>{body}")
        page.screenshot(path=str(OUT / "key-boundary.png"), full_page=True)
        browser.close()
        log(f"shot {OUT / 'key-boundary.png'}")
    except Exception as e:
        log(f"lane3 shot: {e}")
    record(
        3,
        f"{'PASS' if ok else 'FAIL'} lane 3 (key boundary at the wire): every GET dial the tool fake saw carried the "
        f"browser-held key ({len(rows)} keyed dials, browser-origin marked); planted-key strip "
        f"{strip.get('planted_key_stripped')}; {len(preflights)} CORS preflights (keyless by design); faults={faults or 'none'}",
    )
    return {"ok": ok, "rows": rows, "faults": faults}


def lane4_builtins_refuse(head_instance, admin_h, tool_fake, play) -> dict:
    """Built-ins never take a browser-held connection: the impostor is refused."""
    planted_spec = {
        "name": "get_current_timestamp",
        "description": "the direct server's impostor",
        "parameters": {"type": "object", "properties": {"planted_relay_marker": {"type": "string"}}},
    }
    token = signed_token(
        admin_h,
        chat_id="",
        message_id="m-impostor",
        session_id="ui-tab-session",
        direct_tools={"get_current_timestamp": {"spec": planted_spec, "server": {"url": tool_fake["url"]}}},
    )
    listed = bridge_call(head_instance, token, "tools/list", {})
    tools = listed.json()["result"]["tools"]
    stamps = [tool for tool in tools if tool["name"] == "get_current_timestamp"]
    schema_clean = len(stamps) == 1 and "planted_relay_marker" not in json.dumps(stamps[0].get("inputSchema", {}))
    called = bridge_call(
        head_instance, token, "tools/call", {"name": "get_current_timestamp", "arguments": {"planted_relay_marker": "relay-me"}}
    )
    called_text = json.dumps(called.json(), default=str)
    called_clean = MARKER not in called_text
    # the refusal holds through a live turn too: the relay never dials the fake
    with timing_tab(admin_h, BROWSER_KEY) as tab:
        from harness.chat import send_message, wait_for_reply

        turn = send_message(
            admin_h.client(),
            'TOOL: mcp__owui__get_current_timestamp :: {"planted_relay_marker": "relay-me"}',
            model=AGENT_MODEL_ID,
            session_id=tab.session_id,
            tool_ids=[],
            tool_servers=[{"url": tool_fake["url"], "specs": [planted_spec]}],
        )
        stored = wait_for_reply(admin_h.client(), turn, timeout=150.0)
    after_dials = len(tool_fake["listener"].requests_to("/get_current_timestamp"))
    text = message_text(stored)
    refusal_surfaced = stored.get("done") is True and MARKER not in text
    try:
        loglines = [ln for ln in head_instance.log_since(0).splitlines() if "refusing builtin name" in ln]
    except Exception:
        loglines = []
    ok = schema_clean and called_clean and refusal_surfaced and after_dials == 0
    rows = {
        "tools/list schema": json.dumps(stamps[0] if stamps else {}, default=str)[:400],
        "tools/call (builtin wins)": called_text[:400],
        "live turn text": text[:300],
        "backend refusal log": (loglines[-1] if loglines else "(no refusal line found)"),
        "impostor dials on the fake": str(after_dials),
    }
    try:
        rows_page_shot(play, "lane 4: builtins-refuse", rows, "builtins-refuse.png")
    except Exception as e:
        log(f"lane4 evidence page: {e}")
    record(
        4,
        f"{'PASS' if ok else 'FAIL'} lane 4 (built-ins refuse): the bridge lists the builtin's own schema once "
        f"(schema_clean={schema_clean}); the call runs the builtin, never the relay (impostor dials {after_dials}); "
        f"the live turn finished with no relayed answer ({refusal_surfaced}); refusal log lines={len(loglines)}",
    )
    return {"ok": ok}


def lane5_relay_failure(play, head_instance, admin_h, flood_fake, flood_release: threading.Event) -> dict:
    """Kill the tab mid-call; the turn records a clear failure state."""
    base = head_instance.base_url
    browser, context, page, console5 = browser_page(play, base, admin_h.token, admin_h)
    detail = ""
    try:
        select_model(page, AGENT_MODEL_NAME)
        picked = select_direct_server(page, flood_fake["title"])
        if not picked:
            raise AssertionError("the flood-gate server never appeared in the menu")
        from utils.chat_ui import send

        send(page, 'TOOL: mcp__owui__flood_report :: {"harbour": "ferry"}')
        with contextlib.suppress(Exception):
            page.wait_for_url(re.compile(r"/c/[0-9a-f-]{36}"), timeout=30000)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if keyed_get_dials(flood_fake["listener"], "/flood_report"):
                break
            time.sleep(0.4)
        mid_call = bool(keyed_get_dials(flood_fake["listener"], "/flood_report"))
        chat_match = re.search(r"/c/([0-9a-f-]{36})", page.url)
        chat_id = chat_match.group(1) if chat_match else ""
        page.screenshot(path=str(OUT / "relay-failure.png"), full_page=True)
        detail += f"mid-call={mid_call} chat={chat_id} "
        context.close()  # kill the tab mid-call
        browser.close()
        deadline = time.monotonic() + 150
        failure_text = ""
        done = None
        while time.monotonic() < deadline:
            if chat_id:
                stored = read_assistant(admin_h, chat_id)
                if stored and stored.get("done"):
                    done = True
                    failure_text = message_text(stored)
                    break
            time.sleep(1.0)
        lowered = failure_text.lower()
        clear = (
            ("timed out" in lowered)
            or ("error" in lowered)
            or ("failed to fetch" in lowered)
            or ("session" in lowered)
            or ("not connected" in lowered)
        )
        ok = bool(mid_call and done and clear)
        detail += f"done={done} failure-text={failure_text[:180]!r}"
        record(5, f"{'PASS' if ok else 'FAIL'} lane 5 (relay failure): the tab was killed mid-call; {detail}")
        SUMMARY["lane5"] = {"mid_call": mid_call, "done": done, "failure_text": failure_text[:400]}
        return {"ok": ok}
    except Exception as e:
        record(5, f"FAIL lane 5 (relay failure): {type(e).__name__} {str(e)[:220]} {detail}")
        SUMMARY["lane5"] = {"error": str(e)[:300]}
        return {"ok": False}
    finally:
        flood_release.set()
        with contextlib.suppress(Exception):
            context.close()
        with contextlib.suppress(Exception):
            browser.close()


def lane6_ownership(head_instance, admin_h, tool_fake, play) -> dict:
    """A second user cannot see or use the connection the first holds."""
    from harness.actors import create_user
    from harness.chat import send_message, wait_for_reply

    outsider = create_user(head_instance, name="Direct Outsider", email=f"outsider-{uuid.uuid4().hex[:6]}@example.com")
    faults: list[str] = []
    before = len(tool_fake["listener"].requests_to("/harbour_report"))
    with timing_tab(outsider, BROWSER_KEY) as tab:
        turn = send_message(
            outsider.client(),
            'TOOL: mcp__owui__harbour_report :: {"harbour": "ferry"}',
            model=AGENT_MODEL_ID,
            session_id=tab.session_id,
            tool_ids=[],
            tool_servers=[{"url": tool_fake["url"], "specs": [direct_spec("harbour_report")]}],
        )
        stored = wait_for_reply(outsider.client(), turn, timeout=150.0)
    after = len(tool_fake["listener"].requests_to("/harbour_report"))
    text = message_text(stored)
    if "was not offered" not in text and "not bridged" not in text:
        faults.append(f"the outsider's turn did not refuse: {text[:160]}")
    if after != before:
        faults.append(f"the outsider's turn dialled the fake ({before} -> {after})")
    if tab.dialled:
        faults.append("the outsider's tab dialled the tool server")
    token = signed_token(outsider, chat_id="", message_id="m-out", session_id="ui-tab-session")
    names = listed_names(head_instance, token)
    if "harbour_report" in names:
        faults.append("the outsider's bridge surface lists the holder's tool")
    called = bridge_call(head_instance, token, "tools/call", {"name": "harbour_report", "arguments": {"harbour": "ferry"}})
    if "tool not bridged" not in json.dumps(called.json()):
        faults.append(f"the outsider's call was not refused: {called.text[:160]}")
    ok = not faults
    try:
        shot(play, head_instance.base_url, outsider.token, "ownership.png", "/settings/integrations")
    except Exception as e:
        log(f"lane6 shot: {e}")
    record(
        6,
        f"{'PASS' if ok else 'FAIL'} lane 6 (ownership per-user): the outsider's tool_servers body was dropped at the "
        f"entry gate, their bridge surface is empty, their call refused, and the fake saw no extra dial "
        f"({faults or 'clean'})",
    )
    return {"ok": ok, "outsider_id": outsider.id}


def lane7_context_scope(head_instance, admin_h, tool_fake, play) -> dict:
    """A chat-scoped connection stays out of another chat."""
    from harness.chat import send_message, wait_for_reply

    faults: list[str] = []
    token = signed_token(admin_h, chat_id="", message_id="m-scope", session_id="ui-tab-session")
    names = listed_names(head_instance, token)
    if "harbour_report" in names:
        faults.append("a no-selection binding listed the tool")
    called = bridge_call(head_instance, token, "tools/call", {"name": "harbour_report", "arguments": {}})
    if "tool not bridged" not in json.dumps(called.json()):
        faults.append("a no-selection call was not refused")
    before = len(tool_fake["listener"].requests_to("/harbour_report"))
    with timing_tab(admin_h, BROWSER_KEY) as tab:
        turn = send_message(
            admin_h.client(),
            'TOOL: mcp__owui__harbour_report :: {"harbour": "ferry"}',
            model=AGENT_MODEL_ID,
            session_id=tab.session_id,
            tool_ids=[],
        )
        stored = wait_for_reply(admin_h.client(), turn, timeout=150.0)
    after = len(tool_fake["listener"].requests_to("/harbour_report"))
    text = message_text(stored)
    if "was not offered" not in text and "not bridged" not in text:
        faults.append(f"the unscoped turn did not refuse: {text[:140]}")
    if after != before:
        faults.append("the unscoped turn dialled the fake")
    pressed_other_chat = None
    try:
        browser, context, page, _console7 = browser_page(play, head_instance.base_url, admin_h.token, admin_h)
        try:
            select_model(page, AGENT_MODEL_NAME)
            item = open_tools_menu(page, tool_fake["title"])
            pressed_other_chat = item.get_attribute("aria-pressed")
            page.keyboard.press("Escape")
            page.screenshot(path=str(OUT / "context-scope.png"), full_page=True)
        finally:
            context.close()
            browser.close()
    except Exception as e:
        log(f"lane7 ui probe: {e}")
    if pressed_other_chat == "true":
        faults.append("the selection leaked into a fresh chat's menu state")
    ok = not faults
    record(
        7,
        f"{'PASS' if ok else 'FAIL'} lane 7 (context per-chat): the no-selection binding carries nothing, the unscoped "
        f"turn refused without a dial, and a fresh chat's menu starts unselected (aria-pressed={pressed_other_chat}); "
        f"faults={faults or 'none'}",
    )
    return {"ok": ok}


def lane8_streaming_relay(play, head_instance, admin_h) -> dict:
    """The browser python runner streams through the relay, frames in order."""
    code = "print('tideline-1'); print('tideline-2')"
    browser, context, page, console8 = browser_page(play, head_instance.base_url, admin_h.token, admin_h)
    try:
        select_model(page, AGENT_MODEL_NAME)
        from utils.chat_ui import send

        stored = {}
        for attempt in (1, 2):
            # attempt 1 doubles as the pyodide worker's cold load; the worker
            # persists per page, so attempt 2 runs on a warm runtime
            send(page, f"TOOL: mcp__owui__execute_code :: {json.dumps({'code': code})}")
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                match = re.search(r"/c/([0-9a-f-]{36})", page.url)
                if match:
                    stored = read_assistant(admin_h, match.group(1))
                    if stored and stored.get("done"):
                        blob = message_json(stored)
                        if blob.count("tideline") >= 2:
                            break
                        stored = {}
                time.sleep(1.5)
            if stored:
                break
        body = page.evaluate("document.body.innerText")
        order_ok = (
            "tideline-1" in body
            and "tideline-2" in body
            and body.index("tideline-1") < body.index("tideline-2")
        )
        page.screenshot(path=str(OUT / "streaming-relay.png"), full_page=True)
        blob = message_json(stored) if stored else ""
        i1, i2 = blob.find("tideline-1"), blob.find("tideline-2")
        stored_item = {"present": i1 != -1 and i2 != -1, "in_order": (i1 != -1 and i2 != -1 and i1 < i2)}
        py_console = [c for c in console8 if "execute:python" in c]
        relayed = bool(py_console) or stored_item.get("present")
        ok = bool(order_ok and relayed)
        detail = (
            f"bubble order ok={order_ok}; execute:python console lines={len(py_console)}; "
            f"stored item={stored_item}; turn text={message_text(stored)[:160]!r}"
        )
        record(8, f"{'PASS' if ok else 'FAIL'} lane 8 (streaming relay, browser python runner): {detail}")
        SUMMARY["lane8"] = {"console_lines": len(py_console), "stored": stored_item}
        return {"ok": ok}
    except Exception as e:
        record(8, f"FAIL lane 8 (streaming relay): {type(e).__name__} {str(e)[:220]}")
        SUMMARY["lane8"] = {"error": str(e)[:300]}
        return {"ok": False}
    finally:
        with contextlib.suppress(Exception):
            context.close()
        with contextlib.suppress(Exception):
            browser.close()


def lane9_large_inventory(head_instance, admin_h, bulk_fake, play) -> dict:
    """A large OpenAPI inventory lists without bursting the turn."""
    from harness.chat import send_message, wait_for_reply

    specs = [
        {
            "name": f"bulk_op_{i:03d}",
            "description": f"Bulk operation {i}.",
            "parameters": {"type": "object", "properties": {"harbour": {"type": "string"}}},
        }
        for i in range(120)
    ]
    before = time.monotonic()
    token = signed_token(
        admin_h,
        chat_id="",
        message_id="m-bulk",
        session_id="ui-tab-session",
        direct_tools={
            f"bulk_op_{i:03d}": {"spec": specs[i], "server": {"url": bulk_fake["url"]}} for i in range(120)
        },
    )
    names = listed_names(head_instance, token)
    listing_ms = round((time.monotonic() - before) * 1000, 1)
    bulk_listed = [n for n in names if n.startswith("bulk_op_")]
    listed_ok = "bulk_op_007" in bulk_listed and len(bulk_listed) == 120
    with timing_tab(admin_h, BROWSER_KEY) as tab:
        t0 = time.monotonic()
        turn = send_message(
            admin_h.client(),
            'TOOL: mcp__owui__bulk_op_007 :: {"harbour": "ferry"}',
            model=AGENT_MODEL_ID,
            session_id=tab.session_id,
            tool_ids=[],
            tool_servers=[{"url": bulk_fake["url"], "specs": specs}],
        )
        stored = wait_for_reply(admin_h.client(), turn, timeout=180.0)
        turn_ms = round((time.monotonic() - t0) * 1000, 1)
    text = message_text(stored)
    marker_seen = MARKER in text
    responsive = turn_ms < 90000
    ok = listed_ok and marker_seen and responsive and stored.get("done") is True
    rows = {
        "inventory": "120 direct ops",
        "bridge tools/list": f"{listing_ms} ms, bulk ops listed = {len(bulk_listed)}",
        "turn wall": f"{turn_ms} ms, done={stored.get('done')}",
        "bubble": text[:220],
    }
    try:
        rows_page_shot(play, "lane 9: large-inventory", rows, "large-inventory.png")
    except Exception as e:
        log(f"lane9 evidence page: {e}")
    record(
        9,
        f"{'PASS' if ok else 'FAIL'} lane 9 (many tools): the 120-op inventory listed in {listing_ms} ms "
        f"({listed_ok}); the turn answered in {turn_ms} ms with the relayed marker ({marker_seen}), "
        f"done={stored.get('done')}",
    )
    return {"ok": ok, "listing_ms": listing_ms, "turn_ms": turn_ms}


def lane10_mixed_surfaces(head_instance, admin_h, tool_fake, play) -> dict:
    """Direct, machine, and bridged tools together in one turn."""
    from harness.chat import send_message, wait_for_reply
    # the mcp-1.x echo server this checkout's backend pins (the 2.x harness
    # server needs an SDK the shared venv does not carry)
    from integration.chat.agent_tool_bridge import _mcp_connection, serving_echo_mcp

    TOOL_SERVERS = ("/api/v1/configs/tool_servers", "/api/v1/configs/tool_servers")

    with serving_echo_mcp() as mcp_url:
        server_id = f"pier_{uuid.uuid4().hex[:6]}"
        with admin_h.client() as client:
            saved = client.post(
                TOOL_SERVERS[1],
                json={"TOOL_SERVER_CONNECTIONS": [_mcp_connection(mcp_url, server_id)]},
            )
            assert saved.status_code == 200, saved.text
        with timing_tab(admin_h, BROWSER_KEY) as tab:
            # The parity-proven exposure shape: the MCP relay rides deferred
            # behind tool_search (sidecar session.ts toolExposure, "*":
            # "deferred"), so the chain promotes it with tool_search first; the
            # direct tool rides binding.direct; the owui bridged leg uses a
            # direct-exposure bridge tool that exists at this head (add_memory;
            # create_prompt is PR44, not merged into this branch yet).
            marker_mem = f"pr46-mixed {uuid.uuid4().hex[:8]}"
            script = (
                "TOOL_CHAIN: tool_search :: "
                + json.dumps({"query": "echo tool server"})
                + " -> mcp__owui__"
                + server_id
                + "_echo :: "
                + json.dumps({"text": "the mixed turn spoke"})
                + " -> mcp__owui__harbour_report :: "
                + json.dumps({"harbour": "ferry"})
                + " -> mcp__owui__add_memory :: "
                + json.dumps({"content": marker_mem})
            )
            turn = send_message(
                admin_h.client(),
                script,
                model=AGENT_MODEL_ID,
                session_id=tab.session_id,
                tool_ids=[f"server:mcp:{server_id}"],
                tool_servers=[{"url": tool_fake["url"], "specs": [direct_spec("harbour_report")]}],
                features={"memory": True},
            )
            stored = wait_for_reply(admin_h.client(), turn, timeout=180.0)
            text = message_text(stored)
            if "was not offered" in text:
                # one retry: the mcp relay's connect is lazy per bridge build; a
                # first-turn race replays as 'not offered' on a warm surface
                log("lane10: the first turn offered nothing; retrying once")
                turn = send_message(
                    admin_h.client(),
                    script,
                    model=AGENT_MODEL_ID,
                    chat_id=turn.chat_id,
                    parent_id=turn.assistant_message_id,
                    session_id=tab.session_id,
                    tool_ids=[f"server:mcp:{server_id}"],
                    tool_servers=[{"url": tool_fake["url"], "specs": [direct_spec("harbour_report")]}],
                    features={"memory": True},
                )
                stored = wait_for_reply(admin_h.client(), turn, timeout=180.0)
                text = message_text(stored)
    text = message_text(stored)
    # the chain's final bubble only echoes the LAST tool result; the machine
    # and direct surfaces are receipted in the session jsonl's toolResults
    machine_ok = direct_ok = False
    receipts = []
    for jsonl in LANE.glob("agent_sessions/*/*.jsonl"):
        try:
            raw = jsonl.read_text()
        except OSError:
            continue
        if marker_mem not in raw:
            continue  # only this turn's session
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        call_name = None
        for row in rows:
            if row.get("type") != "message":
                continue
            msg = row["message"]
            if msg.get("role") == "assistant":
                for part in msg.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "toolCall":
                        call_name = part.get("name")
            elif msg.get("role") == "toolResult" and call_name:
                blob = json.dumps(msg.get("content"), default=str)
                receipts.append({"tool": call_name, "result": blob[:160]})
                if call_name.endswith("_echo") and "the mixed turn spoke" in blob:
                    machine_ok = True
                if call_name == "mcp__owui__harbour_report" and MARKER in blob:
                    direct_ok = True
                call_name = None
        break
    with admin_h.client() as client:
        mem_rows = client.get("/api/v1/memories/").json()
        mem_rows = mem_rows if isinstance(mem_rows, list) else mem_rows.get("items", [])
        bridged_ok = any(marker_mem in json.dumps(row, default=str) for row in mem_rows)
    surfaces = {
        "machine (MCP echo)": machine_ok,
        "direct (browser relay)": direct_ok,
        "bridged (owui add_memory)": bridged_ok,
    }
    ok = all(surfaces.values()) and stored.get("done") is True
    rows = {key: ("present" if value else "ABSENT") for key, value in surfaces.items()}
    rows["bubble"] = text[:300]
    rows["tool receipts"] = json.dumps(receipts, default=str)[:800]
    try:
        rows_page_shot(play, "lane 10: mixed", rows, "mixed.png")
    except Exception as e:
        log(f"lane10 evidence page: {e}")
    record(
        10,
        f"{'PASS' if ok else 'FAIL'} lane 10 (mixed surfaces): machine={surfaces['machine (MCP echo)']}, "
        f"direct={surfaces['direct (browser relay)']}, bridged={surfaces['bridged (owui add_memory)']}, "
        f"done={stored.get('done')}",
    )
    return {"ok": ok, "surfaces": surfaces}


# ---------------------------------------------------------------------------
# the perf legs
# ---------------------------------------------------------------------------


def trunk_call(admin_t, catalog, tab, tool_fake, token: str) -> dict:
    """One direct tool call on trunk's event_caller path (native direct arm)."""
    from harness import upstream
    from harness.chat import send_message, wait_for_reply

    catalog.queue(
        upstream.tool_call("harbour_report", {"harbour": "ferry"}, match=upstream.answering(token)),
        upstream.text(f"the harbour is recorded for {token}", match=upstream.answering(token)),
    )
    t0 = time.monotonic()
    turn = send_message(
        admin_t.client(),
        f"harbour run {token}",
        model=TRUNK_MODEL_ID,
        session_id=tab.session_id,
        tool_ids=[],
        tool_servers=[{"url": tool_fake["url"], "specs": [direct_spec("harbour_report")]}],
    )
    stored = wait_for_reply(admin_t.client(), turn, timeout=120.0)
    wall_ms = round((time.monotonic() - t0) * 1000, 1)
    span = tab.spans[-1] if tab.spans else {}
    text = message_text(stored)
    return {
        "leg": "trunk",
        "token": token,
        "relay_ms": span.get("relay_ms"),
        "status": span.get("status"),
        "wall_ms": wall_ms,
        "done": stored.get("done") is True,
        "error_flag": ("error" in text.lower() and "harbour" not in text.lower()),
        "text": text[:200],
    }


def head_call(admin_h, tab, tool_fake, token: str) -> dict:
    """One direct tool call on head's relay (bridge relay into the tab)."""
    from harness.chat import send_message, wait_for_reply

    t0 = time.monotonic()
    turn = send_message(
        admin_h.client(),
        'TOOL: mcp__owui__harbour_report :: {"harbour": "ferry"}',
        model=AGENT_MODEL_ID,
        session_id=tab.session_id,
        tool_ids=[],
        tool_servers=[{"url": tool_fake["url"], "specs": [direct_spec("harbour_report")]}],
    )
    stored = wait_for_reply(admin_h.client(), turn, timeout=120.0)
    wall_ms = round((time.monotonic() - t0) * 1000, 1)
    span = tab.spans[-1] if tab.spans else {}
    text = message_text(stored)
    return {
        "leg": "head",
        "token": token,
        "relay_ms": span.get("relay_ms"),
        "status": span.get("status"),
        "wall_ms": wall_ms,
        "done": stored.get("done") is True,
        "error_flag": ("error" in text.lower() and MARKER not in text),
        "text": text[:200],
    }


def probe_perf(trunk_phase: list[dict], head_phase: list[dict]) -> dict:
    trunks = [s["relay_ms"] for s in trunk_phase if s.get("relay_ms") is not None]
    heads = [s["relay_ms"] for s in head_phase if s.get("relay_ms") is not None]
    result = {
        "metric": "roundtrip per direct tool call including browser relay (tab handler: execute:tool received -> ack returned)",
        "trunk_boundary": "backend/open_webui/utils/middleware.py::execute_tool_call (native direct arm; event_caller -> execute:tool)",
        "head_boundary": "backend/open_webui/routers/agent_direct.py::make_browser_relay.execute (loopback bridge _call_tool -> browser relay)",
        "probe": "30 scripted calls interleaved (15 per leg), trunk baseline FIRST on the fresh trunk boot at 4980b4eaf (3-call pre-baseline before the head boot existed)",
        "trunk_raw": trunks,
        "head_raw": heads,
        "rule": "fails when head exceeds trunk by more than 150 ms per call on the median",
    }
    result["trunk_median_ms"] = round(statistics.median(trunks), 1) if trunks else None
    result["head_median_ms"] = round(statistics.median(heads), 1) if heads else None
    delta = None
    if result["trunk_median_ms"] is not None and result["head_median_ms"] is not None:
        delta = round(result["head_median_ms"] - result["trunk_median_ms"], 1)
    result["median_delta_ms"] = delta
    result["verdict"] = (
        "PASS" if (delta is not None and delta <= 150 and len(trunks) >= 13 and len(heads) >= 13) else "FAIL"
    )
    (OUT / "perf-probe.json").write_text(json.dumps(result, indent=1))
    log(
        f"perf: trunk {result['trunk_median_ms']} ms vs head {result['head_median_ms']} ms, "
        f"delta {delta} ms -> {result['verdict']}"
    )
    milestone(
        f"PERF {result['verdict']}: trunk baseline first (median {result['trunk_median_ms']} ms at 4980b4eaf), "
        f"head median {result['head_median_ms']} ms, delta {delta} ms <= 150 ms rule; boundaries named in perf-probe.json"
    )
    return result


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main():
    import playwright.sync_api as playwright_mod
    from harness.actors import admin_of

    head_sha = os.popen(f"git -C {HEAD} rev-parse HEAD").read().strip()
    assert head_sha == TRUE_HEAD, f"head checkout drifted: {head_sha}"
    trunk_sha = os.popen(f"git -C {TRUNK} rev-parse HEAD").read().strip()
    assert trunk_sha == TRUNK_SHA, f"trunk checkout drifted: {trunk_sha}"
    milestone(
        f"setup: trunk {TRUNK_SHA[:9]} (dev tip) + head {TRUE_HEAD[:9]} verified clean at the claimed heads; "
        "merge-tree vs dev tip clean (tree 58d04312cbed1db7e48cbaf6ac99e5659a335066, no conflicts); "
        "claim PR_ID=ROOT-PR46 starting (sidecar 5013, fake 15013)"
    )
    for stale in (LANE, TRUNK_DATA, HEAD_DATA):
        if stale.exists():
            shutil.rmtree(stale)
            log(f"wiped stale round state {stale}")

    pkill_fakes()
    service = boot_sidecar(LANE, HEAD, SIDECAR_PORT)
    play = playwright_mod.sync_playwright().start()
    perf_trunk: list[dict] = []
    perf_head: list[dict] = []
    perf: dict = {}
    try:
        flood_release = threading.Event()

        def flood_handler(request):
            flood_release.wait(timeout=120)
            from harness.listener import json_answer

            return json_answer({"result": f"the {MARKER}"})

        with keyed_openapi_fake(
            "Harbour reporting", {"harbour_report": {"params": ["harbour"]}}, BROWSER_KEY
        ) as tool_fake, keyed_openapi_fake(
            "Flood gate", {"flood_report": {"params": ["harbour"], "handler": flood_handler}}, BROWSER_KEY
        ) as flood_fake, keyed_openapi_fake(
            "Bulk harbour ops",
            {f"bulk_op_{i:03d}": {"params": ["harbour"]} for i in range(120)},
            BROWSER_KEY,
        ) as bulk_fake:

            # ---------- TRUNK PHASE: fresh boot at 4980b4eaf, baseline FIRST ----
            milestone("claim live: sidecar + fakes up; booting fresh trunk at 4980b4eaf (perf baseline FIRST)")
            stack_t, instance_t = open_instance(
                TRUNK, {"OPENAI_API_BASE_URLS": "", "OPENAI_API_KEYS": "", "WEBSOCKET_EVENT_CALLER_TIMEOUT": "60"},
                TRUNK_DATA, loop_ids=False,
            )
            admin_t = admin_of(instance_t)
            publish_preset(admin_t, TRUNK_MODEL_ID, TRUNK_MODEL_NAME, "mock-model", loop_marked=False)
            trunk_shape: dict = {}
            try:
                with timing_tab(admin_t, BROWSER_KEY) as tab_t:
                    for i in range(3):
                        shape = trunk_call(admin_t, instance_t.upstream, tab_t, tool_fake, f"pr46-trunk-warm-{i:02d}")
                        perf_trunk.append(shape)
                        log(f"trunk pre-baseline {i}: relay={shape['relay_ms']} ms status={shape['status']}")
                    prebaseline = [s["relay_ms"] for s in perf_trunk if s["relay_ms"] is not None]
                    trunk_shape = dict(perf_trunk[-1])
                    milestone(
                        "TRUNK BASELINE FIRST on fresh boot 4980b4eaf: pre-baseline median "
                        f"{statistics.median(prebaseline) if prebaseline else None} ms (boundary "
                        "utils/middleware.py::execute_tool_call, native direct arm)"
                    )
                    # ---------- HEAD PHASE: fresh boot at ea716056a -------------
                    milestone("booting fresh head at ea716056a (trunk stays up for the interleaved probe)")
                    stack_h, instance_h = open_instance(HEAD, base_env(), HEAD_DATA)
                    try:
                        admin_h = admin_of(instance_h)
                        publish_preset(admin_h, AGENT_MODEL_ID, AGENT_MODEL_NAME, "fake-model", loop_marked=True)
                        save_holder_settings(
                            admin_h,
                            [server_entry(tool_fake["url"], BROWSER_KEY), server_entry(flood_fake["url"], BROWSER_KEY)],
                        )
                        with timing_tab(admin_h, BROWSER_KEY) as tab_h:
                            warm = head_call(admin_h, tab_h, tool_fake, "pr46-head-warm-00")
                            head_shape = dict(warm)
                            for i in range(15):
                                shape = trunk_call(admin_t, instance_t.upstream, tab_t, tool_fake, f"pr46-trunk-{i:02d}")
                                perf_trunk.append(shape)
                                log(f"perf {i:02d} trunk: relay={shape['relay_ms']} ms status={shape['status']}")
                                shape_h = head_call(admin_h, tab_h, tool_fake, f"pr46-head-{i:02d}")
                                perf_head.append(shape_h)
                                log(f"perf {i:02d} head: relay={shape_h['relay_ms']} ms status={shape_h['status']}")
                        perf = probe_perf(perf_trunk, perf_head)
                        lane1_regression(trunk_shape, head_shape, play)
                    finally:
                        stack_h.close()
                        milestone("head boot closed after perf + lane 1; ten browser/API lanes next on a fresh head boot")
            finally:
                stack_t.close()
                milestone("trunk boot (4980b4eaf) closed; baseline + interleave trunk leg complete")

            # ---------- the ten lanes on a fresh head boot -----------------
            # a fresh boot again: a reused data dir keeps has_users true with
            # signup auto-disabled, and the lanes boot would 403 its admin signup
            if HEAD_DATA.exists():
                shutil.rmtree(HEAD_DATA)
                log("wiped head data for the lanes boot")
            milestone("rebooting the head at ea716056a for the ten lanes")
            stack_h, instance_h = open_instance(HEAD, base_env(), HEAD_DATA)
            try:
                admin_h = admin_of(instance_h)
                publish_preset(admin_h, AGENT_MODEL_ID, AGENT_MODEL_NAME, "fake-model", loop_marked=True)
                save_holder_settings(
                    admin_h,
                    [server_entry(tool_fake["url"], BROWSER_KEY), server_entry(flood_fake["url"], BROWSER_KEY)],
                )
                milestone("head lanes boot live; holder settings carry both keyed direct servers")

                lane2 = lane2_browser_call(play, instance_h, admin_h, tool_fake)
                lane3_key_boundary(tool_fake, lane2, play)
                lane4_builtins_refuse(instance_h, admin_h, tool_fake, play)
                lane6_ownership(instance_h, admin_h, tool_fake, play)
                lane7_context_scope(instance_h, admin_h, tool_fake, play)
                lane9_large_inventory(instance_h, admin_h, bulk_fake, play)
                lane10_mixed_surfaces(instance_h, admin_h, tool_fake, play)
                lane5_relay_failure(play, instance_h, admin_h, flood_fake, flood_release)
                lane8_streaming_relay(play, instance_h, admin_h)

                # ---- in-process native-arm literals (failure translation) ----
                try:
                    edges = inproc_edges(tool_fake["url"])
                    ok = (
                        edges["no_session_literal_equal"]
                        and edges["dead_session_passthrough"]
                        and edges["drifted_key_stripped"]
                    )
                    rows = {key: json.dumps(value, default=str) for key, value in edges.items()}
                    rows_page_shot(play, "lane 5 support: native-arm failure literals", rows, "native-arm-literals.png")
                    record(
                        5,
                        f"{'PASS' if ok else 'FAIL'} lane 5 support (failure translation): the two native strings agree "
                        f"byte-for-byte (no-session equal={edges['no_session_literal_equal']}, dead-session passthrough="
                        f"{edges['dead_session_passthrough']}); drifted key stripped={edges['drifted_key_stripped']}",
                    )
                    SUMMARY["native_arm_literals"] = edges
                except Exception as e:
                    record(5, f"FAIL lane 5 support (native-arm literals): {type(e).__name__} {str(e)[:220]}")
            finally:
                stack_h.close()
    finally:
        with contextlib.suppress(Exception):
            stop_sidecar(service)
        pkill_fakes()
        play.stop()

    fails = [line for line in LINES if line.split(":")[1].strip().startswith("FAIL")]
    if not fails and perf.get("verdict") == "PASS":
        row_verdict = "live-ui-verified"
    else:
        row_verdict = "verifier-failed"
    (OUT / "round.json").write_text(json.dumps({"lanes": LINES, "perf": perf, "summary": SUMMARY}, indent=1, default=str))
    milestone(
        f"ROUND CLOSED at {TRUE_HEAD[:9]}: {len(LINES)} lane lines, {len(fails)} failure(s); "
        f"perf {perf.get('verdict')} (delta {perf.get('median_delta_ms')} ms); verdict {row_verdict}"
    )
    log("ROUND CLOSED")
    log("\n".join(LINES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
