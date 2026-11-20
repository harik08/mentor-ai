#!/usr/bin/env bash
# Read-only Linux inspection. No installs, restarts, configuration edits, or secret reads.
# Run only with the server owner's permission. Some process details need elevated access;
# this script does not request or elevate permissions.
set -u

printf '\nOperating system\n'
cat /etc/os-release
uname -m
getconf _NPROCESSORS_ONLN

printf '\nCurrent load and memory (check Available, not just Free)\n'
uptime
free -h

printf '\nDisk space\n'
df -h / /var /tmp

printf '\nFive-second CPU, swap, and disk sample\n'
if command -v vmstat >/dev/null 2>&1; then
    vmstat 1 5
fi

printf '\nLargest processes: names only, without command arguments\n'
ps -eo pid,comm,%cpu,%mem,rss --sort=-rss | head -n 16

printf '\nListening ports\n'
ss -lntp

printf '\nRunning services\n'
if command -v systemctl >/dev/null 2>&1; then
    systemctl list-units --type=service --state=running --no-pager
fi

printf '\nExisting Docker workloads, if accessible\n'
if command -v docker >/dev/null 2>&1; then
    docker --version
    docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
    docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'
else
    printf 'Docker is not installed or not on PATH. Nothing was installed.\n'
fi

printf '\nInspection finished. A short sample is not a peak-traffic measurement.\n'
