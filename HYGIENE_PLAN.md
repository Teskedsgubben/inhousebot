# Hygiene plan

Small fixes and cleanup for the bot, all found by reading the code (2026-12-05). Each item is meant to be a small, separate change. Tick items off as they land.

The code on this device is the live bot. Fixes only take effect after `sudo systemctl restart inhousebot`, so batch them and restart when no game is open. Before the first fix, commit the current uncommitted code (ban system etc.) on its own so that fixes stay reviewable.

## 1. Data safety (do first)

- [x] **Git backup has not run since 2025-06-21.** Cron fires `gitbackup.sh` at 01:00 and 13:00 (seen in syslog), but `gitbackup.log` has no entries and git has no `auto_data_backup` commits since 2025-06-21. The script has no shebang, uses relative paths for git, and cron starts in `~`. **Done 2026-12-05: the script now has a shebang, cds into the repo and logs errors; the Pi's SSH key was added to GitHub.**
  *Fix:* add `#!/bin/bash`, `cd /home/felix/inhousebot`, and `2>&1` on each command so errors get logged. Run it once by hand to confirm it commits and pushes. Check that the SSH key for the push still works from cron.
- [x] **A failed JSON load silently wipes data.** `loadFromJson` in [users.py:28](users.py#L28) and [games.py:38](games.py#L38) catches every exception and starts with an empty list. The next `writeToJson` would then overwrite the real file with `[]`. **Done 2026-12-05: only a missing file starts empty.**
  *Fix:* only fall back to `[]` on `FileNotFoundError`. On any other error, re-raise so the bot fails to start instead of wiping data.
- [x] **Writes are not atomic.** If the process dies mid-write, the JSON file is left truncated. **Done 2026-12-05: temp file plus os.replace.**
  *Fix:* write to `file.tmp` and then `os.replace()` it over the real file.
- [x] **Some files depend on the working directory.** `transactions.csv` ([users.py:21](users.py#L21)), `plot.png` and `pointsdata.json` ([plotter.py](plotter.py)) use relative paths. This works under systemd only because of `WorkingDirectory=`. **Done 2026-12-05: transactions.csv is no longer written and plot.png uses the absolute path.**
  *Fix:* build these paths from the same base path as the other files.

## 2. Wrong points or stats

- [x] **`/changewinner` adds the result a second time instead of replacing it.** The guard at [games.py:407](games.py#L407) checks `game['winner'] in ['radiant','dire']`, but stored winners are capitalised, so it never triggers. MMR, wins and losses, and points are applied again without reverting the old result. **Done 2026-12-05: reversal rows in the ledger, plus MMR and stats undo. Game 220 is still to be decided.**
  *Fix:* the proper revert is part of [LEDGER_PLAN.md](LEDGER_PLAN.md) (`reversal` rows). Until that lands, compare case-insensitively and block changing a game that already has a winner. Afterwards, decide whether to manually correct game 220 (the TODO at [games.py:409](games.py#L409)).
- [x] **Transaction timestamps are frozen.** The default `date_time=datetime.datetime.now()` in [users.py:365](users.py#L365) is evaluated once at import, so every transaction since 2025-12-28 has the bot's start time. This breaks how `plotter.py` orders spends against games. **Done 2026-12-05: the ledger sets the time per row; transactions.csv is archived.**
  *Fix:* default to `None` and set `now()` inside the function. Existing rows can't be recovered.
- [x] `stats.stats()` ([stats.py](stats.py)) counts games whose winner is `None` as losses. **Done 2026-12-05.**
  *Fix:* iterate over `games.getCompletedGames()`.

## 3. Crashes and broken commands

- [x] `/retroadd` ([bot.py:556](bot.py#L556)) keeps the user and game IDs as strings, so `isUser()` and `getGame()` never match. **Done 2026-12-05.**
  *Fix:* convert both with `int()` after an `isnumeric()` check.
- [x] `/buyperk` for a perk the user already owns calls `user.getName()` on a dict ([users.py:357](users.py#L357)) and raises AttributeError. **Done 2026-12-05: fixed.**
  *Fix:* use `self.getName(discord_id)`, and move the ownership check before the balance check.
- [x] `/bet` with an empty argument (a double space) raises IndexError at [bot.py:219](bot.py#L219). **Done 2026-12-05.**
  *Fix:* split with `.split()` (no argument). The same applies to all the `split(' ')` calls in bot.py.
- [x] `/lobby` crashes when the caller is not in a voice channel ([bot.py:86](bot.py#L86)). **Done 2026-12-05: fixed for /lobby, /winner and /ai.**
  *Fix:* guard on `ctx.author.voice`.
- [x] Two coroutines are not awaited: `ctx.message.delete(delay=...)` ([bot.py:137](bot.py#L137)) and `ctx.message.channel.send("No users in Lobby")` ([bot.py:49](bot.py#L49)). **Done 2026-12-05.**
- [x] `/pointsgraph` with a malformed JSON argument crashes in `json.loads` ([bot.py:408](bot.py#L408)). **Done 2026-12-05.**
  *Fix:* wrap it in try/except and send a usage message.
- [x] Both `/banuser` and `/unbanuser` are defined as Python functions named `banUser` ([bot.py:468](bot.py#L468), [bot.py:482](bot.py#L482)). Registration still works, but the duplicate name is confusing. **Done 2026-12-05.**
  *Fix:* rename the second one to `unbanUser`.

## 4. Dead code and leftovers

- [x] Remove `gameManager.writeTransaction` (it passes `self` twice and is unused), `gameManager.changeWinner` (stub), `userTable.getUserByCustomId` (references the removed `other_ids`), and the duplicate `medals` dict in users.py (already in emojis.py). **Done 2026-12-05. `changeWinner` is now real (ledger reversals).**
- [x] Fix or remove the sort options in `showAllUsers` other than `name` (they read `u['wins']` instead of `u['stats']['wins']`, and are unused). **Done 2026-12-05.**
- [x] Remove `/banish` and `banishMove` (an in-memory list that is never used, plus hardcoded channel IDs), or wire it up properly. **Done 2026-12-05: removed. Bans got `/banlist`, ban/unban by name, and bans shown in /mystats. `/retroadd` was merged into `/forceadd`, which now applies results to finished games.**
- [ ] *(partly done 2026-12-05: `transactions.py`, `dummy.json` and `pointsdata.json` moved out of the repo, and the generated JSON is gitignored)* Remove or `.gitignore` the scratch files: `transactions.py` (empty), `dummy.json`, `pointsdata.json`, `plot.png`, `dota2_test*.py`, `test.py`, and `indicator.py` together with its commented-out uses in games.py. *(indicator removed 2026-12-05)*
- [x] Add `requirements.txt` (`discord.py==2.3.2`, `matplotlib==3.9.0`). **Done 2026-12-05.**
- [x] Update README_DEVS.md: start, stop and restart the bot through the systemd service instead of `./inhousebot.sh &` and `kill`. **Done 2026-12-05.**

- [x] `on_voice_state_update` crashed if the game message had dropped out of discord.py's message cache. **Done 2026-12-05: it now fetches the message.**

## Later / maybe

- Persist the current game to disk (e.g. `current_game.json`) so a restart doesn't lose an open game.
- Cap or rotate `botlog.log`.
- ~~Change `pkill 'python'` in inhousebot.sh~~ **Done 2026-12-05: removed. The script `exec`s python unbuffered and refuses a manual start while the service runs.**
