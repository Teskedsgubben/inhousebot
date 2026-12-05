# Points ledger plan

> **Status: done.** Went live on 2026-12-05 at about 01:17. The migration wrote 3,688 rows, 15 users got a `migration_reconcile` row, and the startup check reported 0 mismatches. The pre-migration data is in `/home/felix/inhousebot_backup_2026-12-05/` and in commit `df0f0bf`. This file is kept as the design record.
>
> **Backfill rebuilt 2026-12-05 ~15:50.** The original replay misdated tips and perks (frozen timestamps) and ignored `/changewinner` double payouts, which caused phantom swings in `/pointsgraph`. The `source='backfill'` rows were replaced (3,688 → 3,737) with a history rebuilt from the #commands channel (real `/winner`, `/changewinner`, `/forceadd`, tip and perk times). It matches all 2,375 known real balances (git snapshots, `/mystats` replies, all-in and "bet too big" replies). The 76 `migration_reconcile` rows are changes the channel doesn't explain, each placed where it first appears. Most fall in Feb 14–19 and Jun 2–16 2024. Balances were unchanged. The pre-rebuild DB is in `/home/felix/inhousebot_backup_2026-12-05/pre_rebuild/`, and the scripts are in `.../rebuild_forensics/`.

## Goal

Today, a user's points are a single number in `users.json` (`user['points']`). Code changes it in place with `users.addPoints()`. There is no record of why the number changed. `transactions.csv` only logs tips and perk purchases. `/pointsgraph` tries to rebuild history by replaying every game and transaction (`plotter.getPointsData`), and that replay has drifted from the real balances since tips and perks were added.

We will replace this with an **append-only points ledger in SQLite**. Every change to a user's points becomes one row, and a balance is simply the sum of that user's rows.

## Decisions

| Question | Decision |
|---|---|
| Storage | **SQLite**, with a `points_ledger` table in `inhouse.db`, using Python's built-in `sqlite3` module (SQLite 3.42 in the venv). |
| Rows | **One row per change in points.** A game gives each affected user one row with their net payout (+ or −). A tip gives two rows: − for the sender and + for the receiver. A perk purchase gives one − row. |
| `user['points']` in users.json | **Kept as a cached copy.** The ledger is the source of truth. The cache is updated on every change and checked against the ledger at startup. |
| Backfill target | **The current balances in `users.json` are the truth.** The backfill must end at exactly these balances. |

## Findings that shape the plan

I replayed all 546 games, tips and perks for all 208 users, on copies of the data, with the existing replay logic, and compared the result with `users.json`:

- **193 users match exactly. 15 do not.** In total the replay overshoots their balances by 33,662 points. The biggest gaps are Feediot player (−15,609), Eddie (−9,853), Pheolix (−7,734) and twaltre (−1,000). The rest are small (±10 to ±500).
- Likely causes:
  - `/changewinner` applies a game's result a second time instead of replacing it, which the replay can't see.
  - Perk and tip timestamps are unreliable, so the replay can't tell exactly when a perk started to apply. 89 of 99 rows in `transactions.csv` share a timestamp with another row, because the time is set once when the bot starts.
  - Possibly some hand edits to `users.json`.
- 8 games have winner `None` and pay out nothing. 177 older games have no stored `odds`, but every bet stores its own `winnings`, so the replay doesn't need odds.
- Games store when they were created, not when they ended.

## Design

### Schema (`inhouse.db`)

```sql
CREATE TABLE points_ledger (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT    NOT NULL,              -- ISO 8601, e.g. 2026-12-05T21:14:03
    user_id   INTEGER NOT NULL,              -- Discord ID
    delta     INTEGER NOT NULL CHECK (delta <> 0),
    reason    TEXT    NOT NULL CHECK (reason IN (
                  'signup', 'game_payout', 'tip_sent', 'tip_received',
                  'perk_purchase', 'reversal', 'admin_adjust', 'migration_reconcile')),
    game_id   INTEGER,                       -- set for game_payout and its reversal
    ref       TEXT,                          -- perk name, or the other user's id for a tip
    group_id  TEXT,                          -- ties together the rows of one action (a tip, a reversal)
    source    TEXT    NOT NULL DEFAULT 'live' CHECK (source IN ('live', 'backfill')),
    note      TEXT
);
CREATE INDEX idx_ledger_user ON points_ledger(user_id, ts);
CREATE INDEX idx_ledger_game ON points_ledger(game_id);
CREATE TABLE schema_version (version INTEGER NOT NULL);
```

- Rows are never updated or deleted. Corrections are new rows (`reversal`, `admin_adjust`).
- Several rows that belong together (both sides of a tip, all payouts of one game, a reversal) are written in **one SQLite transaction**, so they are saved together or not at all.
- A `game_payout` row holds the user's whole net result for that game: the win or loss bonus, every bet's profit or loss, perk effects, and the top-up that keeps balances from going below 10. A user whose net result is 0 gets no row.
- `schema_version` allows later changes to the database, such as possibly giving MMR the same ledger treatment.

### Code changes

1. **New module `ledger.py`** with a `Ledger` class that wraps a single `sqlite3` connection (the bot is single-process). It provides:
   - `append(user_id, delta, reason, game_id=None, ref=None, group_id=None, note=None)`;
   - `append_many(rows)`, which writes several rows in one transaction;
   - `balance(user_id)` and `balances()`, using `SUM(delta) GROUP BY user_id`;
   - `history(user_id)`, which returns `(ts, delta, reason, ...)` rows in time order;
   - `game_rows(game_id)`.

   `ts` is always set inside `append` (`datetime.now()` at call time), never as a default argument. It creates the schema if it is missing.
2. **One write path for points.** `users.addPoints()` is replaced by a method that writes a ledger row and then updates the cached `user['points']`. No other code touches `user['points']`.
3. **Cache and startup check.**
   - `users.getPointsBalance()` keeps reading the cached `user['points']`, which is fast and keeps the rest of the code unchanged, and still subtracts bets in the open game.
   - At startup, the bot compares every cached value with `ledger.balances()`. On a mismatch it logs both values and **overwrites the cache with the ledger value**, because the ledger is the truth.
   - Ordering: the ledger row is committed first and `users.json` is written second. A crash between the two therefore leaves the cache behind, and the next startup repairs it.
4. **`setWinner`** computes `computeUserPayout()` for each user, as today, and writes one `game_payout` row per user with a non-zero result, all in one transaction. It also stores `ended` (the end time) on the game.
5. **Tips** write a `tip_sent` (−) row and a `tip_received` (+) row in one transaction, sharing a `group_id` and pointing at each other through `ref`. **Perk purchases** write one `perk_purchase` (−) row with `ref` set to the perk. `transactions.csv` is no longer written to. Its contents move into the ledger during migration, and the file stays as an archive.
6. **`/changewinner`** looks up the game's existing `game_payout` rows. It writes an exact `reversal` row (opposite `delta`) for each of them, then computes and writes the new payouts. Both steps happen in one transaction, sharing a `group_id`. The MMR and wins/losses counters need the same undo (`computeScoreChanges` with the old winner and the opposite sign). This solves the item in HYGIENE_PLAN.md.
7. **`/pointsgraph`** is rewritten as a running sum over `ledger.history(user_id)`, with time on the x-axis, so tips and perk purchases between games show up as steps. Most of `plotter.getPointsData` and the writing of `pointsdata.json` go away.
8. Optional extra: a `/history [n]` command that shows a user's last n ledger rows.
9. **Backups.** A binary `.db` file in git gives useless diffs, and copying it while a write is in progress can produce a corrupt copy. `gitbackup.sh` therefore:
   - runs a small Python step that writes `ledger_dump.sql` with `conn.iterdump()`, giving a readable text diff in git;
   - also writes a consistent snapshot `inhouse.db.bak` with `conn.backup()`;
   - commits `ledger_dump.sql` alongside the JSON files.

   `inhouse.db` and `inhouse.db.bak` go in `.gitignore`. The `sqlite3` command-line tool is not installed, so this goes through Python. If you'd rather use the CLI, install it with `apt install sqlite3`.

### Migration and backfill

The migration is a one-off script, `migrate_ledger.py`. It never edits `users.json`, `games.json` or `transactions.csv`, and it refuses to run if `inhouse.db` already contains ledger rows.

1. **Replay** history in time order with the same rules the bot uses, extending the existing `plotter.getPointsData` logic to every user. The replayed balance and owned perks at each point feed into the next game, which matters for the floor at 10 and for which perks are active.
   - Each user gets a `signup` row (+100) at `user['joined']`.
   - Each finished game, in ID order, gets one `game_payout` row per affected user, timestamped at the game's `created` time.
   - Tips (two rows each) and perk purchases come from `transactions.csv`. Each is placed before the first game created after it (the same rule plotter uses today). Their timestamps are wrong, so this ordering is only approximate. That is acceptable because step 2 corrects the end result.
   - All of these rows have `source = 'backfill'`.
2. **Reconcile against the current balances (the source of truth).** For every user, take `diff = users.json points − replayed sum`. If `diff ≠ 0`, write one `migration_reconcile` row with that delta, dated at the migration time, with a note saying it covers changes from before the ledger. By construction, every user's ledger sum then equals their current balance, so nobody's points change. Today this affects 15 users.
3. **Dry run first.** By default the script builds everything in a temporary database and prints a report: rows per reason, users with a correction row and its size, and a check that every ledger sum matches `users.json`. Only `--write` creates `inhouse.db`.
4. **Verify the history.** Plot a few users from the new ledger, especially the 15 with correction rows, and sanity-check them against their old `/pointsgraph`.

### Rollout (on the live device)

1. Land the related hygiene fixes first: **commit the current uncommitted code**, fix the git backup, and make JSON writes atomic. (The fix for frozen timestamps comes built into `ledger.append`.)
2. Build and test the ledger code offline, against **copies** of the data files and a throwaway database. Run `migrate_ledger.py` dry runs on copies until the report is clean.
3. Choose a time with no open game. Then:
   1. `sudo systemctl stop inhousebot`.
   2. Back up the three data files (copy plus git commit).
   3. Run the migration with `--write`.
   4. Deploy the code.
   5. `sudo systemctl start inhousebot`.
   6. Check the startup consistency log (it should report 0 mismatches) and run `/test`, `/mystats` and `/pointsgraph`.
4. Rollback: stop the bot, check out the previous code, and start it again. The old code reads `user['points']`, which the new code keeps up to date, so it carries on from the correct balances. Ledger rows written in the meantime would have to be rebuilt by rerunning the migration later.
5. Update CLAUDE.md to describe the ledger once it is live.

## Out of scope / later

- The same ledger approach for MMR and win/loss stats.
- Writing a hold row when a bet is placed, together with saving the open game to disk, so that bets survive a restart.
- Moving `users.json` and `games.json` into the same SQLite database.
