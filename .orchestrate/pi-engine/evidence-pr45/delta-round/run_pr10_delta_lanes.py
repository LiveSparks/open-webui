"""ROOT-PR45-DELTA: the ten PR10 lanes' fresh head legs at b957a668e.

Delta methodology (per brief): the kit module round (LANES1 claim) already ran
lanes 2/4/5/6/7/8/9 fresh at the head with the in-claim rebuilt frontend, the
width claims asserted lanes 4/5/9 geometry, and lane 1's TRUNK leg is carried
from the prior b10d33263 round record (evidence-pr45/regression-ui.png; the
b957a668e diff touches only the Chat.svelte card wrappers, not the trunk
surface). This claim boots the HEAD fresh and runs the runner-side legs:

- lane 1 head leg: browser plain stop/redo/regenerate regression
  (regression-ui-head.png) — the steer note is the only head-side difference.
- lane 3: stop and redo at the head (ui-stop-redo.png).
- lane 10: edit a message and resend (edit-resend-ui.png) over the PR3 fork
  path without the aborted-turn interrupt rebuild.

No perf (carried PASS from the prior round; the fix is a wrapper div around
two mounts, nothing on the send path), no review video (the review-gate set
predates the wrapper-only fix and stands per brief).

Run through the serial wrapper:
  bash /root/open-webui/.orchestrate/pi-engine/locks/serial-run.sh PR_ID=... \
    /tmp/open-webui-tests/.venv/bin/python /var/tmp/root-verify/pr10/run_pr10_delta_lanes.py
"""

import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/var/tmp/root-verify/pr10")
os.environ["TMPDIR"] = "/var/tmp"

import run_pr10_lanes as P  # noqa: E402  reuses the verified boot/journey helpers

P.OUT = Path("/tmp/swarm-pr10/delta")
P.OUT.mkdir(parents=True, exist_ok=True)

DELTA_HEAD = "b957a668eaf6b00697f0f07ae4db6a935a641685"
AGENT_MODEL_ID = P.AGENT_MODEL_ID
SUBAGENT_SETTINGS = {
    "ENABLE_SUBAGENTS": True,
    "SUBAGENTS_BACKGROUND_ENABLED": True,
    "SUBAGENTS_MAX_CONCURRENT": 20,
    "SUBAGENTS_MAX_ASYNC": 20,
    "SUBAGENTS_MAX_ITERATIONS": 256,
    "SUBAGENTS_MAX_OUTPUT": 30000,
    "SUBAGENTS_SYSTEM_PROMPT": "",
}


def main():
    import playwright.sync_api as playwright_mod

    head_sha = os.popen(f"git -C {P.HEAD} rev-parse HEAD").read().strip()
    assert head_sha == DELTA_HEAD, f"head checkout drifted: {head_sha}"
    assert (Path(P.HEAD_BUILD) / "index.html").is_file(), "the pr10 build artifact is missing"

    play = playwright_mod.sync_playwright().start()
    try:
        service_h = P.R.boot_sidecar(Path("/tmp/pr10-head-lane"), P.HEAD, 5010)
        stack_h, instance_h = P.boot(
            {"loop_ids": AGENT_MODEL_ID, "fake_port": 15010}, P.HEAD, P.HEAD_BUILD, 5010, "head"
        )
        try:
            admin_h = P.admin_of(instance_h)
            P.publish_preset(admin_h, AGENT_MODEL_ID, "Agent Subagents Test")
            P.http_preflight(admin_h, AGENT_MODEL_ID, "head", instance=instance_h)
            with admin_h.client() as client:
                client.post("/api/v1/configs/subagents", json=SUBAGENT_SETTINGS).raise_for_status()

            # lane 1 head leg (trunk leg carried from the prior round record)
            notes_head = P.stop_and_redo(
                play, instance_h.base_url, admin_h.token, "Agent Subagents Test",
                flag=AGENT_MODEL_ID, slug="regression-ui-head.png", leg="head", actor=admin_h,
            )
            P.log(json.dumps(notes_head))
            P.record(
                1,
                f"PASS lane 1 head leg fresh at {head_sha}: mid-stream stop closes the turn, the redo turn is clean, "
                "regenerate echoes clean (regression-ui-head.png); trunk leg CARRIED per brief from the prior "
                "b10d33263 round record (evidence-pr45/regression-ui.png; the delta touches only the Chat.svelte "
                "card wrappers)",
            )
            # lane 3
            notes_3 = P.stop_and_redo(
                play, instance_h.base_url, admin_h.token, "Agent Subagents Test",
                flag=AGENT_MODEL_ID, slug="ui-stop-redo.png", leg="delta", actor=admin_h,
            )
            P.log(json.dumps(notes_3))
            P.record(3, f"PASS stop-and-redo fresh at {head_sha}: aborted turn closed, new turn clean, regenerate clean (ui-stop-redo.png)")
            # lane 10
            lane10 = P.edit_and_resend(
                play, instance_h.base_url, admin_h.token, "Agent Subagents Test",
                flag=AGENT_MODEL_ID, actor=admin_h,
            )
            P.log(f"lane10 notes {lane10}")
            P.record(
                10,
                f"PASS edit-resend fresh at {head_sha}: the edited turn re-sent over the PR3 fork path; the aborted-turn interrupt rebuild is absent" if lane10
                else "FAIL edit-resend",
            )
        finally:
            stack_h.close()
            P.R.stop_sidecar(service_h)
            P.R.pkill_fakes()
    finally:
        play.stop()

    (P.OUT / "delta-round.json").write_text(
        json.dumps({"head": head_sha, "lanes": [1, 3, 10], "method": "delta: trunk leg carried, all head legs fresh"}, indent=1)
    )
    P.log("delta lanes closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
