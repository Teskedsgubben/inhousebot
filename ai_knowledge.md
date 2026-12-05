# How InhouseBot works (reference for /ai answers)

Discord bot for DHIL, the Dota House Inhouse League: 5v5 Dota 2 inhouse games (Radiant vs Dire) with fake points, betting and an inhouse MMR.
Commands are text messages starting with `/`. Unless stated otherwise they only work in #commands. Commands marked (registered) need you to be registered.

## Channels
- #commands: where commands go. #games: one message per game, with team reactions. #leaderboard: the full leaderboard, refreshed automatically after games and tips. #instructions: the README, posted by /updateinstructions.
- Voice: Lobby, Radiant and Dire.

## Registering
- `/register`: creates your account with 100 points and 3000 MMR.
- Joining a team through a reaction registers you automatically.
- `/setname <name>` (registered): changes your display name in the league. Names must be unique. Spaces are allowed.

## Game flow
1. `/newgame [name]` (registered, works in #commands or #games): posts the game in #games. Without a name it's called "<your name>'s game". Only one game can be open at a time. Users banned from game management can't use it.
2. Join by reacting with the Radiant or Dire creep on the game message. Teams have at most 5 players. If you're in voice, you're moved to the Radiant or Dire channel. Removing your reaction leaves the team. The observer (ward) reaction lets you spectate.
3. If you join the Radiant or Dire voice channel manually without being in the game, the bot moves you back to Lobby and pings you. Observers, and anyone when both teams are full, are left alone.
4. Betting is open for **16 minutes** after the game is created (see Betting).
5. `/winner radiant|dire|none [comment]` (registered): ends the game, pays out points, updates MMR and win/loss, archives the game, moves everyone from Radiant/Dire voice (and the caller's channel) to Lobby, and refreshes #leaderboard. `none` ends the game without points or MMR changes. Users banned from game management can't use it.
- If the bot restarts while a game is open, that game (its teams and bets) is lost.

## Betting
- `/bet <amount> [team]` (registered). Amount is a number, `all` (your whole balance) or a percentage like `50%`.
- Players in the game can only bet on their own team, and the team can be left out. Betting on the other team is refused ("322"). Non-players must name a team: `radiant`, `dire` or `random`.
- `random` picks a team for you and gives +10% winnings.
- All-in (betting your whole balance) gives +17% winnings. The midas perk gives +5% (not on random bets). Bonuses add up: winnings = odds × bet × (1 + bonuses), rounded to whole points. Example: all-in 200 at 1.8 odds → winnings 421, profit +221.
- The odds are locked in when the bet is placed, and the bot replies with the potential winnings. You can place several bets.
- Your balance is your points minus your open bets in the current game. You can't bet more than that.
- If a player switches to the other team after betting, the bet is discarded. Leaving the team makes it count again.

## Odds
- Based on each team's total inhouse MMR. Empty slots and unknown players count as 3000.
- odds(team) = 1.8 × (2 × other_team_mmr / total_mmr)², rounded to 2 decimals. Even teams give 1.8 each, and the underdog pays more.
- The odds at the end of the game are stored with the game.

## Points and payouts
- New users start with 100 points.
- Per game: a win gives +50 (+20 with inflation) and a loss gives 0 (+10 with win-win).
- Winning bet: + (winnings − bet). Losing bet: − bet (only 90% of it with hedged).
- Cheerleader: a non-player whose bets are all on one team, with a bet above 10, also gets half of the win (or loss) points.
- Nobody drops below **10 points** after a game; the bot tops you up to 10.
- Every points change is stored in a points ledger. `/pointsgraph` plots it.
- `/tip <amount> <exact name>` (registered): gives points to another player. You must keep at least 10 points (open bets count against you). The name must match their display name exactly.

## Perks
- `/showperks`: lists the perks, their cost and their effect. `/buyperk <perk>` buys one with your points (once each, permanent).
- The list with costs is appended below.

## MMR
- Starts at 3000, changes by ±25 per game.
- During your first 10 games (calibration) you get an extra (10 − games played) × 25 per game, and your MMR shows as "Uncalibrated (N games left)".
- MMR only affects odds, not points.

## Leaderboard and stats
- `/leaderboard` or `/scoreboard`: the top 6 by points, with you highlighted. `/scoreboard -full`: everyone. `/updateleaderboard` (registered) refreshes #leaderboard.
- Medals are based on your points' position between the lowest and highest on the leaderboard (Herald up to Divine). First place is Immortal.
- `/mystats` (same as `/stats -me`): your points, MMR, wins/losses and perks.
- `/stats -full`: everyone's stats. `/stats -vs`: your win/loss record with and against every other player.
- `/pointsgraph`: graph of your points over time. Add others with a JSON list of exact names: `/pointsgraph ["name1","name2"]`.

## Fun and misc
- `/test`: replies "I'm awake mf". `/roll`: a number 0–100 with commentary (works in any channel). `/rollall`: rolls for everyone in the Lobby voice channel.
- `/lobby`: moves everyone in Radiant/Dire voice (and the caller's channel) to Lobby.
- `/banlist`: lists banned users (everyone can use it). `/mystats` also shows if you're banned.
- `/commands`: points to #instructions. `/updateinstructions` (registered): reposts the README in #instructions.

## Admin-only commands
- `/forceadd <game_id> <radiant|dire> <player>` or `/forceadd <game_id> <team> ["player1","player2"]` (names or discord ids): adds players to the current game or to a finished one. In a finished game the player's result is applied as if they had played: win or loss, MMR, and points (a win gives +50, perks count, never below 10). /changewinner later reverses it correctly.
- `/changewinner <game_id> <radiant|dire>`: fixes the winner of a finished game. It reverses the old points, MMR and win/loss, then applies the new result.
- `/updategame <game_id>`: re-renders a game's message in #games.
- `/banuser <name or discord id>` and `/unbanuser <name or discord id>`: ban or unban someone from game management (/newgame and /winner).
- `/purge -f <this-channel-name>`: deletes the messages in the current channel.

## /ai (everyone)
`/ai <free text>` in English or Swedish, in #commands. Non-admins can send at most 5 requests per 20 seconds, because it runs on a free tier. It can:
- create a game;
- add, remove or move players (by name);
- set or change a winner;
- ban or unban;
- move everyone to Lobby;
- show a game, a player, the leaderboard or a points graph;
- answer questions about the bot.

Each action has the same rights as the normal command:
- Everyone can ask questions, show things and move everyone to Lobby.
- Registered players who aren't banned can also create a game and set the winner.
- Only admins can add, remove or move players, change a winner, or ban and unban.

Anything that changes something is listed first, and only runs after the person who asked reacts ✅ within 60 seconds.
