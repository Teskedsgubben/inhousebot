import sqlite3
import datetime
import uuid

# Every change to a user's points is one row in points_ledger. A balance is the sum of a user's rows.
# Rows are never updated or deleted: mistakes are corrected by adding new rows (reversal, admin_adjust).

SCHEMA_VERSION = 1

REASONS = (
    'signup',               # starting points for a new user
    'game_payout',          # a user's net result for one game (win/loss bonus, bets, perks, floor top-up)
    'tip_sent',             # negative side of a tip, ref = receiver
    'tip_received',         # positive side of a tip, ref = sender
    'perk_purchase',        # ref = perk name
    'reversal',             # undoes earlier rows, e.g. when /changewinner changes a game's result
    'admin_adjust',         # manual correction by an admin
    'migration_reconcile',  # brings backfilled history in line with the balances at migration time
)

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS points_ledger (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT    NOT NULL,
    user_id   INTEGER NOT NULL,
    delta     INTEGER NOT NULL CHECK (delta <> 0),
    reason    TEXT    NOT NULL CHECK (reason IN ({', '.join(repr(r) for r in REASONS)})),
    game_id   INTEGER,
    ref       TEXT,
    group_id  TEXT,
    source    TEXT    NOT NULL DEFAULT 'live' CHECK (source IN ('live', 'backfill')),
    note      TEXT
);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON points_ledger(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_ledger_game ON points_ledger(game_id);
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
"""

COLUMNS = ('ts', 'user_id', 'delta', 'reason', 'game_id', 'ref', 'group_id', 'source', 'note')


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def newGroupId(prefix: str):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class Ledger:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(SCHEMA)
            if self.conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
                self.conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))

    def close(self):
        self.conn.close()

    @staticmethod
    def row(user_id, delta, reason, game_id=None, ref=None, group_id=None, note=None, ts=None, source='live'):
        '''Builds a row dict for append_many'''
        return {
            'ts': ts or now(), 'user_id': int(user_id), 'delta': int(delta), 'reason': reason,
            'game_id': game_id, 'ref': None if ref is None else str(ref), 'group_id': group_id,
            'source': source, 'note': note
        }

    def append(self, user_id, delta, reason, **kwargs):
        '''Writes one row. Returns the list of rows written (empty if delta is 0).'''
        return self.append_many([self.row(user_id, delta, reason, **kwargs)])

    def append_many(self, rows: list):
        '''Writes several rows in one transaction: all of them are saved, or none.
        Rows with delta 0 are skipped. Returns the rows actually written.'''
        rows = [r for r in rows if r['delta'] != 0]
        for r in rows:
            if r['reason'] not in REASONS:
                raise ValueError(f"Invalid ledger reason: {r['reason']}")
        with self.conn:
            self.conn.executemany(
                f"INSERT INTO points_ledger ({', '.join(COLUMNS)}) VALUES ({', '.join('?' for _ in COLUMNS)})",
                [tuple(r[c] for c in COLUMNS) for r in rows]
            )
        return rows

    def count(self):
        return self.conn.execute("SELECT COUNT(*) FROM points_ledger").fetchone()[0]

    def balance(self, user_id):
        return self.conn.execute(
            "SELECT COALESCE(SUM(delta), 0) FROM points_ledger WHERE user_id = ?", (int(user_id),)
        ).fetchone()[0]

    def balances(self):
        '''Returns {user_id: balance} for every user with ledger rows'''
        return {r[0]: r[1] for r in self.conn.execute("SELECT user_id, SUM(delta) FROM points_ledger GROUP BY user_id")}

    def history(self, user_id):
        '''All rows of a user in time order'''
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM points_ledger WHERE user_id = ? ORDER BY ts, id", (int(user_id),))]

    def gameNetChanges(self, game_id):
        '''Returns {user_id: net delta} of all rows tied to a game (payouts and earlier reversals)'''
        return {r[0]: r[1] for r in self.conn.execute(
            "SELECT user_id, SUM(delta) FROM points_ledger WHERE game_id = ? GROUP BY user_id", (int(game_id),))}

    def backupTo(self, path: str):
        '''Consistent copy of the database, safe while the bot is writing'''
        target = sqlite3.connect(path)
        with target:
            self.conn.backup(target)
        target.close()

    def dumpSql(self, path: str):
        '''Plain-text SQL dump, for readable git diffs'''
        with open(path, 'w') as output:
            for line in self.conn.iterdump():
                output.write(line + '\n')
