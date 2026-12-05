#!/bin/bash
# Started by systemd (inhousebot.service). Manage the bot with:
#   sudo systemctl restart|stop|start inhousebot
cd /home/felix/inhousebot || exit 1

# Refuse a manual start while the service is running, so two copies never run at once.
# (systemd sets INVOCATION_ID for the processes it starts.)
if [ -z "$INVOCATION_ID" ] && systemctl is-active --quiet inhousebot; then
    echo "inhousebot is already running as a systemd service; use: sudo systemctl restart inhousebot" >&2
    exit 1
fi

# exec: python replaces this shell, so systemd tracks and stops the bot itself.
# -u: unbuffered output, so print() lines reach botlog.log immediately. Errors (stderr) go to journalctl.
exec /home/felix/inhousebot/botvenv/bin/python -u /home/felix/inhousebot/bot.py >> /home/felix/inhousebot/botlog.log
