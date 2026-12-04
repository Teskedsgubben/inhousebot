'''Called by gitbackup.sh. Writes a readable SQL dump of inhouse.db (committed to git)
and a consistent binary snapshot inhouse.db.bak (not committed). Safe while the bot is running.'''
import os
import sqlite3

here = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(here, 'inhouse.db')

if not os.path.isfile(db_path):
    print("No inhouse.db yet, skipping ledger backup")
else:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    snapshot = sqlite3.connect(os.path.join(here, 'inhouse.db.bak'))
    with snapshot:
        conn.backup(snapshot)
    snapshot.close()
    tmp = os.path.join(here, 'ledger_dump.sql.tmp')
    with open(tmp, 'w') as output:
        for line in conn.iterdump():
            output.write(line + '\n')
    os.replace(tmp, os.path.join(here, 'ledger_dump.sql'))
    conn.close()
    print("Ledger backed up to ledger_dump.sql and inhouse.db.bak")
