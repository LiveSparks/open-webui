#!/bin/bash
# Watchdog for the session-0010 parallel wave (pr14 + gate9). Observes only;
# the coordinator reads the log at drain points and acts.
LOG=/root/open-webui/.orchestrate/pi-engine/inbox/watchdog-0010.log
INBOX=/root/open-webui/.orchestrate/pi-engine/inbox
STALE_S=1800
echo "$(date -u +%FT%TZ) watchdog-0010 started" >> "$LOG"
while true; do
  avail=$(awk '/MemAvailable/{printf "%.0f", $2/1024}' /proc/meminfo)
  load=$(cut -d' ' -f1 /proc/loadavg)
  disk=$(df -h / --output=pcent | tail -1 | tr -d ' %')
  lock="[free]"
  [ "$(fuser /root/open-webui/.orchestrate/pi-engine/locks/heavy.lock 2>/dev/null | tr -d ' ')" != "" ] && lock="HELD by $(fuser /root/open-webui/.orchestrate/pi-engine/locks/heavy.lock 2>/dev/null | tr -d ' ')"
  heavy=$(pgrep -c -f 'serial-run.sh|uvicorn|pytest' 2>/dev/null)
  procs=$(pgrep -c -f 'sidecar/dist|openai_fake|vite build|npm run build|svelte-kit build' 2>/dev/null)
  line="$(date -u +%FT%TZ) ram_avail=${avail}MB load=${load} disk_used=${disk}% heavy_lock=${lock} heavy_procs=${heavy} build_procs=${procs}"
  # milestone staleness
  for f in "$INBOX"/pr14-milestones.log "$INBOX"/gate9-milestones.log "$INBOX"/ci-offload-milestones.log; do
    name=$(basename "$f" -milestones.log)
    if [ -f "$f" ]; then
      age=$(( $(date +%s) - $(stat -c %Y "$f") ))
      if [ "$age" -gt "$STALE_S" ]; then
        line="$line | ${name} SILENT ${age}s"
      else
        line="$line | ${name} alive ${age}s"
      fi
    fi
  done
  if [ "$avail" -lt 600 ]; then line="$line | WARN_LOW_RAM"; fi
  echo "$line" >> "$LOG"
  sleep 60
done
