# InhouseBot — context for future sessions

Discord bot for "DHIL" (Dota House Inhouse League): organises 5v5 Dota 2 inhouse games in one Discord server and runs a fake-currency **points + betting** economy and an **inhouse MMR** on top of them. Written in 2024 in a hobby style and mostly untouched until December 2026. On 2026-12-05, points moved to an SQLite ledger and an `/ai` command was added (open to everyone, with per-action permissions).

## Runtime / deployment

**This device is the one running the live bot. It is not a dev machine.** The bot is a casual one for a group of friends, not a serious production system. Still, any edit to the code or data here affects the bot people actually use once it restarts, and restarts drop any open game. There is no separate dev or staging copy.

- **Host**: Raspberry Pi `tinker` (Ubuntu, arm64), user `felix`. The bot runs from this directory.
- **Python 3.11** venv in `botvenv/` (gitignored): `discord.py 2.3.2` (which brings `aiohttp`), `matplotlib 3.9`, `numpy`. SQLite comes from Python's built-in `sqlite3`. There is no requirements.txt. Avoid installing packages into the live venv when possible.
- **How it runs**: the systemd unit `/etc/systemd/system/inhousebot.service` is enabled and starts at boot (`User=felix`, `WorkingDirectory=/home/felix/inhousebot`, `Restart=on-failure`). It runs `ExecStart=inhousebot.sh`, which `exec`s `botvenv/bin/python -u bot.py >> botlog.log`, so systemd tracks the python process directly. The script refuses to start by hand while the service is active.
- **Restart** (needed after any code change, because Python doesn't hot-reload): `sudo systemctl restart inhousebot`. Status: `systemctl status inhousebot`. Stop: `sudo systemctl stop inhousebot`. `sudo` needs a password, so Claude can't run these; ask the user to.
  - **Before restarting**, check #games for an open game. The current game lives only in memory, so a restart loses its teams and bets.
  - Don't start the bot by hand or with `kill`. Always go through systemctl.
- **Logs**: `journalctl -u inhousebot` holds discord.py logging and tracebacks (they go to stderr). `print()` output (stdout) goes to `botlog.log` in the repo. It is gitignored. Python runs unbuffered (`-u`), so prints show up immediately.
- **Quick test**: send `/test` in Discord. The bot replies "I'm awake mf".
- **Backups**: cron runs `gitbackup.sh` at 01:00 and 13:00. It runs `backup_ledger.py`, which writes a readable dump `ledger_dump.sql` and a consistent snapshot `inhouse.db.bak` (gitignored). It then commits `games.json users.json transactions.csv ledger_dump.sql` as `auto_data_backup` and pushes to `origin` (`git@github.com:Teskedsgubben/inhousebot.git`). Output and errors go to `gitbackup.log`.
- **Secrets**: `creds.json` holds the Discord token and `.env` holds `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`). Both are gitignored. Never print or commit them.
- `README_DEVS.md` has the original (minimal) dev setup notes.

## Files

| File | Role |
|---|---|
| `bot.py` | Entry point. Has all Discord commands and events, channel checks and admin checks. Runs `bot.run()` at import. |
| `games.py` | `gameManager`: the current game, the game archive, odds, bets, payouts and game-message rendering. |
| `users.py` | `userTable`: the user list, the points cache, MMR, perks, bans and scoreboard rendering. All points changes go through `applyPointChanges()`. |
| `ledger.py` | `Ledger`: the append-only SQLite points ledger (`points_ledger` table in `inhouse.db`). |
| `ai.py` | `/ai` support: the Gemini REST call (via aiohttp), the tool definitions, player-name matching and action planning. It has no Discord code. |
| `migrate_ledger.py` | One-off migration that built `inhouse.db` on 2026-12-05. It refuses to run on a database that already has rows. |
| `backup_ledger.py` | Called by `gitbackup.sh`. Writes `ledger_dump.sql` and `inhouse.db.bak`. |
| `emojis.py` | Singleton `emojis` with custom server emoji strings (`<:Name:id>`) and `medal(ratio)`, which maps leaderboard position to a Dota medal. |
| `stats.py` | `/stats -vs`: head-to-head ally/enemy win rates against every other user. |
| `plotter.py` | `/pointsgraph`: plots a running sum of the user's ledger rows over time, saved to `plot.png`. |
| `config.json` | Channel IDs (`Instructions, Leaderboard, Games, Commands, Lobby, Radiant, Dire`), emoji names and `admins` (name → discord id). Committed to git. |
| `creds.json` | `{"token": ...}`. Gitignored and **secret**, so never print it or commit it. |
| `games.json` | Archive of finished games (~550). **Live data.** |
| `users.json` | Registered users (~200). **Live data.** |
| `inhouse.db` | SQLite points ledger. **Live data and the source of truth for points.** Gitignored; it is backed up through `ledger_dump.sql`. |
| `transactions.csv` | Old log of perk purchases and tips, kept as an archive since 2026-12-05. The bot no longer writes to it. |
| `ai_knowledge.md` | Reference for `/ai` answers: every command (user and admin), the game flow, betting, odds, payouts, perks and MMR. Contains no infrastructure details, because it is sent to Gemini. |
| `README.md` | User-facing instructions. `/updateinstructions` posts it into #instructions, split on `\n#`. |
| `dota2_test*.py`, `test.py`, `dummy.json`, `pointsdata.json`, `transactions.py` (empty) | Scratch or leftover files. `*test*` is gitignored. |

`path = '/home/felix/inhousebot/'` is hardcoded in `bot.py` for all files the bot uses: creds, config, `.env`, `users.json`, `games.json`, `inhouse.db` and `plot.png`.

## Architecture

- `bot.py` creates `users = userTable(...)` and then `games = gameManager(..., users=users)`. The two hold references to each other (`users.game_manager`), because the points balance subtracts open bets and payouts need users.
- **Persistence**: each JSON file is loaded into memory at startup and rewritten in full by `writeToJson()` after changes. Writes are atomic (a temp file is swapped in). A missing file starts empty, and a corrupt file stops startup.
- **Points ledger**: every change in points is one row in `points_ledger`, and rows are never updated or deleted. Reasons are `signup`, `game_payout` (one net row per user per game), `tip_sent`/`tip_received` (two rows sharing a `group_id`), `perk_purchase`, `reversal`, `admin_adjust` and `migration_reconcile`. The `source` column is `backfill` for migrated history and `live` otherwise.
  - `user['points']` in users.json is a **cached copy**. `users.applyPointChanges(rows)` commits the ledger rows first, then updates the cache and users.json.
  - At startup, `users.syncWithLedger()` compares the cache with the ledger sums and fixes the cache from the ledger. It refuses to start if the ledger is empty.
  - The history before 2026-12-05 was replayed from games and transactions. 15 users got a `migration_reconcile` row (dated at the migration) so their totals match their balances at that time, which were the source of truth.
- **`/changewinner`** (`games.changeWinner`) writes `reversal` rows that cancel the game's net ledger changes. It also undoes MMR and wins/losses (`users.removeScore`; the calibration bonus is only approximate for older games), then applies the new result. `setWinner` refuses a game that already has a winner and stores `ended`.
- **The current game exists only in memory** (`gameManager.current_game` and `current_message_ptr`). It is appended to `game_list` and written to disk only when `/winner` is called. **A restart while a game is open loses its teams and bets.**
- Commands use the `/` prefix as old-style text commands (`commands.Bot(command_prefix='/')`), not slash/app commands. Args are parsed by hand with `ctx.message.content.split(' ')`.
- Most commands only work in #commands (`verifyCorrectChannel`). Passing `user=` also requires the caller to be registered. Admin commands check `ctx.author.id in config['admins'].values()`.
- Users are matched by Discord user ID (an int). Names are display names and can be changed with `/setname`.

## Game flow

1. `/newgame [name]` (#commands or #games): if no game is active, it posts the rendered game message in #games and adds the radiant creep, dire creep and observer reactions.
2. Players react with a creep to join a team (max 5 per team). Unregistered users are auto-registered. Players in voice are moved to the Radiant or Dire voice channel. Removing the reaction leaves the team.
3. `on_voice_state_update`: if someone not in the game joins the Radiant or Dire voice channel while a game is open (with fewer than 10 players and no observer reaction), they are moved back to Lobby and pinged.
4. `/bet <n|n%|all> [radiant|dire|random]`: bets close **16 min** after creation. Players can only bet on their own team. Odds are fixed at the time each bet is placed.
5. `/winner radiant|dire|none [comment]` freezes the odds into `game['odds']`, applies MMR and points (unless `none`), archives the game, moves everyone to Lobby and refreshes #leaderboard.

## Economy rules (games.py / users.py)

- New user: 100 points and 3000 MMR. Points never drop below **10** after a payout.
- **Odds**: `1.8 * (2*(total - team)/total)^2`, using team MMR sums. Empty slots and unknown players count as 3000.
- **Bet winnings** = `odds * bet * (1 + 0.17 all-in + 0.10 random + 0.05 midas)`. Midas does not apply to random bets.
- **Payout** (`computeUserPayout`): a win gives +50 (+20 with `inflation`). A loss gives 0 (+10 with `win-win`). A winning bet adds `winnings - bet`. A losing bet costs `-bet` (90% of it with `hedged`). With `cheerleader`, a non-player who bets more than 10 on a single side gets half the win or loss payout.
- **MMR**: ±25 per game, plus `(10 - games_played) * 25` extra during the first 10 calibration games.
- **Perks** (`users.getAllPerks()`): win-win 1500, cheerleader 2000, inflation 3000, hedged 5000, midas 5000.
- **Medal**: based on position between the min and max points on the leaderboard. Rank 1 gets Immortal.
- `/tip n name` transfers points. Tipping below 10 points is not allowed.

## Data shapes

```jsonc
// games.json: list of
{"id": 555, "name": "...", "created": "YYYY-MM-DD HH:MM", "message_id": <discord msg id>,
 "emoji": "<:X:id>", "bets": [{"user": id, "bet_value": n, "bet_team": "radiant", "winnings": n}],
 "teams": {"radiant": [ids], "dire": [ids]}, "winner": "Radiant|Dire|None", "comment": "", "odds": {"radiant": 2.05, "dire": 1.57}}
// users.json: list of
{"id": id, "name": "...", "joined": "YYYY-MM-DD", "points": n, "mmr": n, "stats": {"wins": n, "losses": n}, "perks": ["midas"], "bans": ["game_mgmt"]?}
// transactions.csv
user,item_type,item_spec,cost,date_time   // item_type: perk|tip; for tips, item_spec = target user id
```

Older records may be missing `odds`, `comment` or `bets` (the `bans` key is optional). Values in `winner` are capitalised.

## /ai command

`/ai <free text>` works in #commands for **everyone**. Each action keeps the rights of its normal command, set in `ai.PERMISSIONS`:
- admin only: add, remove or move players, change winner, ban or unban;
- registered and not `game_mgmt`-banned: create a game, set the winner;
- anyone: lobby, show actions, reply.

`ai.planActions` enforces these rules in Python (its defaults deny). Gemini is offered all tools, each labelled with who may use it and whether this user may (`ai.toolsFor`), so it can answer "that's admin only" instead of "impossible". The label only informs the model; the Python check is what enforces it. Non-admins are rate limited to 5 requests per rolling 20 s per user (`AI_RATE_LIMIT`/`AI_RATE_WINDOW` in bot.py, in memory) to spare the free-tier quota.
- The text goes to Gemini (`ai.askGemini`, REST `generateContent` with function calling, default model `gemini-3.6-flash`, because 3.8-flash was very slow on the free tier). Gemini can only choose from `ai.TOOLS`:
  - create a game;
  - add, remove or move players;
  - set or change the winner;
  - ban or unban (game_mgmt);
  - move everyone to Lobby;
  - show a game, a player, the leaderboard or a points graph;
  - `reply`: answer in the chat with text, e.g. "how do I unlock perks?". Replies have a sarcastic tone, set in `ai.SYSTEM_PROMPT`. To answer questions, each call also sends `ai_knowledge.md` (the full command and rules reference written for the AI), `README.md` and the perk list from `users.getAllPerks()`. All three are re-read on every call. **When commands or economy rules change, update `ai_knowledge.md` too.**
- The request is sent as "Request from admin|player (not an admin) <name>: <text>", so the model resolves "me"/"my" itself. `.env` is re-read on every call, so key or model changes need no restart.
- `ai.planActions` validates each call against the current state and resolves player names **locally** (`resolvePlayer`: exact, prefix, substring, then fuzzy; ambiguous matches are refused). Only the admin's text, the admin's name and the public instructions are sent to Google, never user data.
- Anything that changes state is listed and runs only after the requester reacts ✅ within 60 s. Show requests run immediately.
- `bot.runAiAction` executes the actions using the same helpers as the normal commands: `postNewGame`, `finishCurrentGame`, `moveEveryoneToLobby` and `refreshGameMessage`.
- When adding a new capability: add a tool to `ai.TOOLS`, a branch in `ai._planOne`, and a branch in `bot.runAiAction`.

## Commands

User commands: `/ai <text>` `/test /roll /rollall /lobby /commands /register /setname /newgame /bet /winner /tip /mystats /stats -me|-full|-vs /pointsgraph ["name",...] /scoreboard [-full] /leaderboard /showperks /buyperk <perk> /updateleaderboard /updateinstructions /banlist`

Admin commands: `/banuser <name|id>`, `/unbanuser <name|id>`, `/purge -f <channel-name>`, `/forceadd <game_id> <team> <player | ["names or ids"]>`, `/changewinner <game_id> <team>`, `/updategame <game_id>`

`/forceadd` (`games.forceAdd`, also used by `/ai`) on a finished game applies the player's result: win/loss and MMR (`addScore`), plus one `game_payout` ledger row with the change in their payout for that game, floored at 10. `/changewinner` reverses it through the ledger like any other payout. Forceadds before 2026-12-05 never paid out, and the rebuilt history reflects that.

## Working on this repo

- Planned small fixes and cleanup are tracked in `HYGIENE_PLAN.md`. `LEDGER_PLAN.md` is the design record of the ledger migration, which is done.
- **Be careful with live data.** Don't rewrite `games.json`, `users.json` or `inhouse.db` without a copy, never edit `user['points']` by hand (write an `admin_adjust` ledger row instead, or the startup check will undo it), and don't run scripts whose `__main__` block writes files (`stats.py` writes dummy.json, `plotter.py` writes plot.png and pointsdata.json) without thinking. Edits to the JSON files while the bot runs will be overwritten by the bot's in-memory state.
- Code changes take effect only after `sudo systemctl restart inhousebot` (see Runtime). Ask the user before restarting, since friends may be mid-game.
- There are no tests. To exercise logic offline, copy the JSON files to a scratch folder and run `migrate_ledger.py --data-dir <copy> --write` to get a scratch ledger. Then import `Ledger`/`userTable`/`gameManager` with those copies. Importing `bot.py` starts the bot.
- Develop larger changes in a git worktree or branch, not in the live checkout. If the bot crashes, systemd restarts it from this folder and would pick up half-finished code.
- Some code comments and game names are in Swedish.
