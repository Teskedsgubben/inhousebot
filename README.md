# InhouseBot Instructions

*Welcome to DHIL - The Dota House Inhouse League*

**Protip**: Mute the commands channel, it may get messy...

### Quickstart
 
- Start a new game with `/newgame gamename` in *#commands*
- Join teams by reacting to the creeps in *#games*
- Place bets with `/bet XXX` or `/bet XXX team`
- After the game, set winning team with `/winner team`

### Playing a game

Typing `/newgame` in the *#commands* channel creates a new game in the *#games* channel. You can add a name to the game like `/newgame gamename` when creating it. 

The bot now posts the game in the *#games* channel as a professionally styled message. The bot adds reactions with a Radiant <:Creep_Radiant:1207041014481682502> and Dire <:Creep_Dire:1207041042780790784> creep automatically. Players can join the respective team by clicking that creep, which will automatically move them into the *:loud_sound: Radiant* or *:loud_sound: Dire* voice channel. Trying to move into those voice channels manually will move you back to the Lobby, unless you marked observer or both teams are full.

For a limited time after creating the game, players can place their bets. Players that have joined the game can do so like `/bet 100` to place a bet of 100 on their own team. Players not in the game can bet on any team like `/bet 100 radiant`. Note that joining the other team after placing that bet will discard it, no 322 here. Leaving the team will activate it again though.

When the game is over, register the winner of the current game with `/winner team` to close the game. This moves all players back into the *:loud_sound:Lobby* channel and archives the match data.

All players in the match have their Inhouse MMR updated after the game. Each player in the winning team is awarded 50 points, regardless of bets. Players with bets on the losing team have their points taken away, while players with bets on the winning team receive their earnings.

### Points system

The Dota House Inhouse League is the third most prestigious league in the world according to the New York Times\*. While you do have an MMR, the real skill, that also determines your medal, revolves around *Points*. When registering to the league, the new player recieves 100 points to start. Each game victory grants an additional 50 points. 

However, the action starts when you get into the betting game! When a new game is created, it is open for bets during the initial betting period. When you enter a game, you can bet on your own team with points from your points pool. If your team wins, you get your earned winnings based on your bet multiplied by that team's odds at the time your bet was placed. 

You can boost your winnings even further! Daring to go all in will boost your winnings by 17%. As a spectator, you can bet on any team, or on *random* to boost your winnings another 17%! There are also perks you can unlock, that increase your points gain in various ways.

And don't worry, your points never fall below 10, so you always have something to gamble with. This feature was added because one of our creators instantly lost everything and thought it sucked.

*\* This is not entirely true*

### MMR system

The Inhouse MMR works almost just like the DotA MMR, but with one key difference! It's completely different. With that we mean it has no correlation to your DotA MMR as mechanics like balanced shuffle, immortal draft etc will spread out DotA MMRs across the teams. A low ranked player that plays above their level will therefore have a higher Inhouse MMR than a much higher ranked player that plays below their level. See how that works?

Other than that, it works very similarly. Upon registration you get assigned a default value of 3000 MMR. Each game gives or takes 25, with the calibration period taking more per game.

This MMR value is used when computing the odds of the game. This inderectly implies that the odds are not based on skill, but only relative performance. It's up to you to identify the opportunities where it's completely wrong and place a massive bet, pushing you to the top of the scoreboard!

### Ask the bot with /ai

Can't remember a command? Just ask, in English or Swedish: `/ai how do perks work?`, `/ai what are the odds based on?`, `/ai show the leaderboard` or `/ai start a game called friday feed`. The bot knows every command and rule, and answers with all the respect you deserve. If you ask it to change something, it lists what it will do and waits for you to react ✅ first.

It can only do what you could do yourself with the normal commands, so adding or moving players, changing winners and bans stay admin only. It runs on a free tier, so you get at most 5 requests per 20 seconds. Don't spam it, or it stops answering for everyone.

### List of commands

*DHIL Commands*
- **/ai**: Ask the bot anything, or tell it what to do in plain words
- **/setname**: Change your display name in the DH Inhouse League
- **/newgame**: Starts a new game in the *#games* channel
- **/bet**: Bet your points on a team, use "all" to go all in
- **/winner**: Registers a winner to the current game and shuts it down
- **/stats**: Shows statistics based on passed flags
- **/mystats**: Your stats, shorthand for /stats -me
- **/leaderboard**: Show the summarized scoreboard for all players
- **/showperks**: Show the perk you can buy and their benefit
- **/buyperk**: Redeem a perk from the perks list

*Other Commands*
- **/test**: See if the bot is even alive
- **/roll**: Roll a number between 0-100
- **/rollall**: Roll a number between 0-100 for all players in the *Lobby* voice channel
- **/lobby**: Moves everyone in the *Radiant* and *Dire* voice channels to *Lobby*
- **/banlist**: See who is banned from creating games and setting winners