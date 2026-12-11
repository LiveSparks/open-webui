# PR1 swarm lane kit — shared instructions for every lane

## Head under test
`ce85b46f5beb5f8be38ef9be55071ed977dc4f85` on `feat/pi-sidecar`, PR 28 on `LiveSparks/open-webui`. Do not test any other SHA.

## Checkout (yours alone; never touch another lane's directory)
```sh
git -C /root/open-webui worktree add /tmp/lane-pr1-<n> ce85b46f5beb5f8be38ef9be55071ed977dc4f85 --detach
git clone -q https://github.com/LiveSparks/open-webui-tests /tmp/lane-pr1-<n>-tests
```

## Boot
```sh
export AGENT_SIDECAR_LANE_DIR=/tmp/lane-pr1-<n>-state
/tmp/lane-pr1-<n>-tests/agent_sidecar/boot_sidecar.sh start /tmp/lane-pr1-<n> <port>
```
Port is `893<lane number>` (lane 4 uses 8934, lane 10 uses 8940). `stop` tears down. Logs and JSONL land under your `AGENT_SIDECAR_LANE_DIR`. See `/tmp/lane-pr1-<n>-tests/agent_sidecar/README.md` for the scripted provider's prompt keys (`ECHO:`, `TOOL_ECHO`, `COUNT_HISTORY`, `SLOW`, `LONG`) and the route contract.

## Screenshots
This machine has no Playwright and no Chromium, so browser screenshots are impossible for these API-surface lanes. Substitute honestly: save your primary evidence (the terminal transcript of your scenario: curl outputs, log lines, JSONL excerpts) as `/tmp/swarm-pr1/worker-<n>/<slug>.png` using this renderer, which needs no browser or image library:

```sh
python3 /root/open-webui/.orchestrate/pi-engine/briefs/png.py /tmp/swarm-pr1/worker-<n>/<slug>.png "evidence text or @file.txt"
```
It renders black text on white into a real PNG. Create the directory first. Do not fake a browser shot you did not take; a rendered evidence PNG with the real transcript is the accepted form for PR1.

## Report shape
`PASS` or `ISSUES` or `BLOCKED` on the first line. Then: the lane id, the exact commands you ran, the pass-criteria check against what you observed, the screenshot path, and any issue you can prove. A worker that can prove a defect lists every issue, not only the first. Never touch another lane's directory, port, or state. Remove your worktree (`git worktree remove --force /tmp/lane-pr1-<n>`) and stop your processes before reporting.
