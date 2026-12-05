#!/bin/bash
# Run by cron (01:00 and 13:00). Commits the live data files and pushes them.
cd /home/felix/inhousebot || exit 1
LOG=/home/felix/inhousebot/gitbackup.log
{
    printf '%(%Y-%m-%d %H:%M)T\n' -1
    /home/felix/inhousebot/botvenv/bin/python /home/felix/inhousebot/backup_ledger.py
    git stage games.json users.json transactions.csv
    [ -f ledger_dump.sql ] && git stage ledger_dump.sql
    git commit -m auto_data_backup
    git push
} >> "$LOG" 2>&1
