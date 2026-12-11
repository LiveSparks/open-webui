## Why

A chat should run on the pi sidecar through one bridge. The sidecar streams pi's raw session events; the Python backend translates them into the stream the existing chat response machinery consumes, so the wire the browser sees does not change.

## What changed

- `backend/open_webui/routers/agent.py` holds the sidecar client and the translator: pi-native SSE in, the Responses stream the standard handler already reduces out, with status pills, tool-call cards, errors, and usage riding as marked lines the agent handler dispatches through the chat's own emitter.
- `process_chat_response` routes responses carrying the `x-agent-loop` marker to the agent handler; `generate_chat_completion` dispatches models named in `AGENT_LOOP_MODEL_IDS` to the sidecar loop.
- Stop posts the sidecar `abort` route and finalizes the turn with partial content. A send during an active run posts to the `steer` route and closes; the running stream continues in place (issue 6). Edit-resend restores the session to just before the resent turn through the new `fork` route (issue 27, ADR 0005). The inlet handoff carries the prompt head plus the new turn only; the outlet stays where it is.
- The sidecar registry gained the eviction policy of ADR 0006: 15 minute idle TTL, a cap of 50 loaded sessions evicted LRU-first, running and background-children guards, and loaded/running/evicted counts in `GET /health`. This is the one sidecar change outside the brief's core file list, agreed here: the eviction decision assigns PR3 the registry's lifecycle, and edit-resend needed the fork route.

## Scope

Covers the event splice, the sidecar contract the splice needs, and the parity module. Leaves out the send-during-generation UI change (PR10), the tool bridge (PR4), and approvals and `request:user_input` callbacks beyond the envelope channel they will ride.

## Tradeoffs

- The translator targets the Responses streaming vocabulary and reuses `handle_responses_streaming_event`, rather than emitting envelope frames itself. That keeps persistence and delta throttling in one place; the cost is one indirection between pi's events and the wire.
- Steering closes the steering request's own stream and lets the running stream carry the reply. The steered turn's assistant record stays empty until PR10 reworks the interaction.

## Blast Radius

Chats for models named in `AGENT_LOOP_MODEL_IDS` take the new loop; the feature is off until a deployment sets that variable, so the default path is untouched. The sidecar changes affect every deployment that runs the sidecar, but the registry behavior on a healthy deployment only gets smaller.

## Verification

- `pytest integration/chat/agent_event_bridge.py` on [the parity fork](https://github.com/LiveSparks/open-webui-tests/tree/agent-event-bridge-parity): 6 passed at head against the scripted provider, covering the envelope output items, stop, steering, the edit-resend fork, the tool roundtrip with status pills, and error frames.
- Sidecar: lint, typecheck, and 21 specs pass, including the new eviction spec (idle TTL, the cap's LRU order, the running and children guards, rebuild-from-JSONL with history intact).
- Browser proof at head with the scripted provider: streaming bubble, tool status pill mid-run, and history intact after reload. Screenshots in `/tmp/swarm-pr3/owner/` for the review gate.

Verification evidence for this run lives in `/tmp/pr3-work/.orchestrate/evidence-pr3/`.
