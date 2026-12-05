import os
import json
import random
import datetime
import stats
from emojis import emojis
from ledger import newGroupId

date_format = "%Y-%m-%d %H:%M"

# def getRandomEmoji():
#     return random.choice([
#         '<:Invoker:849442548044660777>',
#         '<:Earthshaker:849443338772152360>',
#         '<:Mars:849444978034737242>',
#         '<:Rapier:850828789947564053>',
#         '<:ClockHead:859597036310233121>',
#         '<:PudgeArcana:849636106383130664>',
#         '<:DChook:848629647116730389>',
#         '<:TechiesMine:843852928351338516>'
#     ])

class gameManager:
    def __init__(self, filename: str = None, users = None):
        self.filename = filename
        self.current_game = None
        self.current_message_ptr = None
        self.users = users
        self.users.setGameManager(self)
        if self.filename:
            self.loadFromJson()
        else:
            self.game_list = []
    
    def loadFromJson(self):
        # Only a missing file means 'start empty'. A corrupt file must stop the bot,
        # otherwise the next write would replace the real data with an empty list.
        try:
            with open(self.filename) as input:
                self.game_list = json.load(input)
            # for game in self.game_list:
        except FileNotFoundError:
            self.game_list = []
            print(f"No game json found at: {self.filename}")
    
    def writeToJson(self):
        # Write to a temp file and swap it in, so a crash mid-write never leaves a truncated file
        try:
            tmp = self.filename + '.tmp'
            with open(tmp, 'w') as output:
                json.dump(self.game_list, output)
            os.replace(tmp, self.filename)
        except Exception as e:
            print(f"Failed to write json to: {self.filename} ({e})")

    def getBlankGame(self):
        return {
            "id": None,
            "name": None,
            "created": None,
            "message_id": None,
            "emoji": emojis.getRandomGameEmoji(),
            "bets": [],
            "teams": {
                "radiant": [],
                "dire": [],
            },
            "winner": None,
            "comment": None
        }
    
    def getGameOdds(self, requested_team: str = None, game_id: int = None):
        game = self.getGame(game_id)
        avg_odds = 1.8
        if not game:
            return {'radiant': avg_odds, 'dire': avg_odds}
        if 'odds' in game.keys() and game['winner']:
            return game['odds']
        mmrs = {}
        fallback_mmr = self.users.getBlankUser()['mmr']
        for team in ['radiant', 'dire']:
            mmr_sum = 0
            for player in game['teams'][team]:
                mmr = self.users.getUserMMR(player)
                if mmr:
                    mmr_sum += mmr
                else:
                    mmr_sum += fallback_mmr
            mmr_sum += (5-len(game['teams'][team]))*fallback_mmr
            mmrs.update({team: mmr_sum})
        odds = {}
        tot_mmrs = mmrs['radiant'] + mmrs['dire']
        for team in ['radiant', 'dire']:
            team_odds = round(avg_odds * (2*(tot_mmrs - mmrs[team]) / tot_mmrs)**2,2)
            odds.update({team: team_odds})
        if not requested_team:
            return odds
        else:
            return odds[requested_team.lower()]
    
    def getNewGameId(self):
        if not self.game_list:
            return 1
        return 1+max([game['id'] for game in self.game_list])
    
    def startNewGame(self, name = None):
        if self.getGame():
            return None
        game = self.getBlankGame()
        game['id'] = self.getNewGameId()
        game['name'] = f"Game_{game['id']}" if not name else name
        game['created'] = datetime.datetime.now().strftime(date_format)
        
        self.current_game = game
        return self.showGame()

    def getGame(self, game_id: int = None):
        if not game_id or (self.current_game is not None and self.current_game['id'] == game_id):
            return self.current_game
        else:
            game = [game for game in self.game_list if game["id"] == game_id]
            if not game:
                return None
            return game[0]
        
    def getAllGames(self):
        return self.game_list
    
    def getGameNameAndId(self, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return "No game found"
        return f"game **{game['name']}** with ID **{game['id']}**"

    def getGameByMessageId(self, message_id):
        if self.current_game:
            if self.current_game['message_id'] == message_id:
                return self.current_game
        for game in self.game_list:
            if game['message_id'] == message_id:
                return game
        return None
    
    def getPlayersByMessageId(self, message_id):
        game = self.getGameByMessageId(message_id)
        if not game:
            return []
        return game['teams']['radiant'] + game['teams']['dire']
    
    def getPlayers(self, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return []
        return game['teams']['radiant'] + game['teams']['dire']

    def getGameMessageId(self, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return None
        return game['message_id']
    
    def addToTeam(self, discord_id, team: str, game_id: int = None):
        game = self.getGame(game_id = game_id)
        if not game:
            return False
        team = team.lower()
        players = game['teams']['radiant']+game['teams']['dire']
        if discord_id in players:
            return False
        if len(game['teams'][team]) >= 5:
            return False
        game['teams'][team].append(discord_id)
        if game_id:
            self.writeToJson()
        
        return True
    
    def forceAdd(self, discord_id, team: str, game_id: int = None):
        """Adds a player to a team, in the current game or in a finished one. Returns (ok, message).
        For a finished game, the player's result is applied as if they had been in the team when the winner was set:
        win/loss, MMR and points (the change in their payout for that game, with the 10-point floor)."""
        game = self.getGame(game_id)
        if not game:
            return False, f"No game with id {game_id} found"
        team = team.lower()
        name = self.users.getName(discord_id)
        finished = game is not self.current_game
        settle = finished and (game['winner'] or 'none').lower() != 'none'
        perks = self.users.getUserPerks(discord_id)
        payout_before = self.computeUserPayout(discord_id, game['id'], None, perks) if settle else 0
        if not self.addToTeam(discord_id, team, game['id'] if finished else None):
            return False, f"Couldn't add {name} to {team.capitalize()} in game {game['id']}: already in the game or team full"
        if not settle:
            return True, f"Added {name} to {team.capitalize()} in game {game['id']}"

        mmr_before = self.users.getUserMMR(discord_id)
        self.users.addScore(discord_id, 1 if team == game['winner'].lower() else -1)
        mmr_change = self.users.getUserMMR(discord_id) - mmr_before
        balance = self.users.getPointsBalance(discord_id, include_bets=False)
        delta = self.computeUserPayout(discord_id, game['id'], None, perks) - payout_before
        if balance + delta < 10:
            delta = 10 - balance
        self.users.applyPointChanges([self.users.ledger.row(
            discord_id, delta, 'game_payout', game_id=game['id'], note=f"force-added to {team} after the game")],
            write=False)
        self.users.writeToJson()
        result = 'win' if team == game['winner'].lower() else 'loss'
        return True, (f"Added {name} to {team.capitalize()} in game {game['id']} ({result}: "
                      f"{delta:+} points, {mmr_change:+} MMR)")

    def addBet(self, discord_id, bet_value: int, team: str):
        game = self.getGame()
        if not game:
            return "No active game"
        created = datetime.datetime.strptime(game['created'], date_format)
        now = datetime.datetime.now()
        minutes_since_creation = (now-created).total_seconds()/60
        if minutes_since_creation > 16:
            return "Bets for this game have closed"
        random_team = False
        if team.lower() == 'random':
            random_team = True
            team = random.choice(['radiant','dire'])
        if team.lower() not in [t.lower() for t in self.getBlankGame()['teams'].keys()]:
            return f"{team} is not a valid team?"
        bonus_all_in = 0.17*(self.users.getPointsBalance(discord_id, include_bets=False) == bet_value)
        bonus_random = 0.10*random_team
        bonus_midas = 0.05*(self.users.hasPerk(discord_id, 'midas') and not random_team)
        winnings = round(self.getGameOdds(team)*bet_value*(1+bonus_all_in+bonus_random+bonus_midas))
        bet = {
            'user': discord_id,
            'bet_value': bet_value,
            'bet_team': team,
            'winnings': winnings
        }
        game['bets'].append(bet)
        
        return f"{bool(bonus_all_in)*'ALL IN BET! '}{self.users.getName(discord_id)} placed a {random_team*'RANDOM '}bet of {bet_value} on the {team.capitalize()}. Potential winnings: **{winnings}** (+{winnings-bet_value})"

    def getTotalBetValue(self, discord_id = None, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return 0
        if not discord_id:
            return sum([bet['bet_value'] for bet in game['bets']])
        else:
            return sum([bet['bet_value'] for bet in game['bets'] if bet['user'] == discord_id])


    def getPlayerTeam(self, discord_id, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return None
        if discord_id in game['teams']['radiant']:
            return "Radiant"
        if discord_id in game['teams']['dire']:
            return "Dire"
        return None
    
    def removeFromTeam(self, discord_id, team: str):
        if not self.getGame():
            return False
        team = team.lower()
        if discord_id not in self.current_game['teams'][team]:
            return False
        self.current_game['teams'][team].remove(discord_id)
        
        return True

    # ╚ ╔ ╝ ╗ ║ ═ ╠ ╣ ╩ ╦ ╬ 
    def showGame(self, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return f"No game to show"
        message  = f"# {emojis.getEmoji('dotahouse')}   INHOUSE GAME   {game['emoji']}\n"
        message += f"> **{game['name']}**\n"
        message += f"> **Game ID**: {game['id']}\n"
        message += f"> **Date**: {game['created']}\n"
        message += f"```diff\n╔{'═'*21}╦{'═'*21}╗\n"
        message += f"║ {'{0:^20}'.format('RADIANT')}║{'{0:^20}'.format('DIRE')} ║\n"
        message += f"╠{'═'*21}╬{'═'*21}╣\n"
        empty = '-empty-'
        radiant = list([self.users.getName(player) for player in game['teams']['radiant']])
        radiant.extend([None]*(5-len(radiant)))
        dire = list([self.users.getName(player) for player in game['teams']['dire']])
        dire.extend([None]*(5-len(dire)))
        for p in range(5):
            radiant_player = '{0:<20}'.format(radiant[p][:20]) if radiant[p] else '{0:^20}'.format(empty)
            dire_player = '{0:>20}'.format(dire[p][:20]) if dire[p] else '{0:^20}'.format(empty)
            message += f"║ {radiant_player}║{dire_player} ║\n"
        message += f"╠{'═'*21}╬{'═'*21}╣\n"
        
        odds = self.getGameOdds(game_id=game_id)
        message += f"║ {'{0:^20}'.format('Odds: '+str(odds['radiant']))}║{'{0:^20}'.format('Odds: '+str(odds['dire']))} ║\n"
        message += f"╚{'═'*21}╩{'═'*21}╝\n\n"
        message += f"± {'{0:<18}'.format('Player bets')}{'{0:>8}'.format('Bet')} {'{0:>8}'.format('Team')} {'{0:>7}'.format('Pot')}\n"
        for bet in game['bets']:
            message += self.betSymbol(bet['bet_team'], game['winner'])
            message += f" {'{0:<18}'.format(self.users.getName(bet['user'])[:18])}{'{0:>8}'.format(bet['bet_value'])} {'{0:>8}'.format(bet['bet_team'].capitalize())} {'{0:>7}'.format(bet['winnings'])}\n"
        if not game['winner']:
            win_status = 'Active game!'
        elif game['winner'].lower() == 'none':
            win_status = 'None...'
        else:
            win_status =  f"{game['winner']} " + emojis.getEmoji(f"creep_{game['winner'].lower()}")
        message += f"```\n## Winner: {win_status}"
        if 'comment' in game.keys() and game['comment']:
            message += f"\n*\"{game['comment']}\"*"

        return message
    
    def betSymbol(self, bet_team, winning_team):
        if winning_team is None:
            return '•'
        if winning_team.lower() == 'none':
            return '×'
        if winning_team.lower() == bet_team.lower():
            return '+'
        return '-'
        

    def showUserStats(self, discord_id, args:list = None):
        allowed_args = ['-full', '-me', '-vs']
        if len(args) == 0 or args[0] not in allowed_args:
            return f"Need to specify flags from: {allowed_args}"
        if args[0] == '-me':
            return self.users.showUser(discord_id)
        if args[0] == '-vs':
            return stats.pvpStats(self, self.users, discord_id, args)
        if args[0] == '-full':
            return self.users.showAllUsers()
        return
    
    def getCompletedGames(self):
        return [g for g in self.game_list if g['winner'].lower()!='none']

    def setMessagePtr(self, message_ptr, game_id: int = None):
        game = self.getGame(game_id)
        if not game:
            return
        if not game_id:
            self.current_message_ptr = message_ptr
        game['message_id'] = message_ptr.id

    def getMessagePtr(self):
        '''Returns the message pointer to the current game.
        Archived games only store the message id.'''
        return self.current_message_ptr
    
    # Shorthands for user functions
    def getAllPerks(self):
        return self.users.getAllPerks()

    def computeScoreChanges(self, game_id: int = None):
        game = self.getGame(game_id)
        scores = {}
        if not game:
            return scores
        for team, players in game['teams'].items():
            for player in players:
                if team.lower() == game['winner'].lower():
                    scores.update({player: 1})
                else:
                    scores.update({player: -1})
        return scores

    def computeUserPayout(self, discord_id, game_id: int = None, balance: int = None, perks: list = []):
        game = self.getGame(game_id)
        payout = 0
        if not game:
            return 0
        
        win_payout = 50 + 20*('inflation' in perks)
        loss_payout = 10*('win-win' in perks)
        
        cheerleader = 'cheerleader' in perks
        for team, players in game['teams'].items():
            if discord_id in players:
                cheerleader = False
                if team.lower() == game['winner'].lower():
                    payout += win_payout
                else:
                    payout += loss_payout

        player_bets = [b for b in game['bets'] if b['user'] == discord_id]
        if cheerleader:
            for bet in player_bets:
                if bet['bet_team'] != player_bets[0]['bet_team']:
                    cheerleader = False
        
        for bet in player_bets:
            if bet['bet_team'].lower() == game['winner'].lower():
                payout += bet['winnings']-bet['bet_value']
                if cheerleader and bet['bet_value'] > 10:
                    payout += win_payout/2
                    cheerleader = False
            else:
                payout += -bet['bet_value']*(1-0.1*('hedged' in perks))
                if cheerleader and bet['bet_value'] > 10:
                    payout += loss_payout/2
                    cheerleader = False
        if balance is not None:
            if balance + payout < 10:
                payout = -balance + 10
        return round(payout)

    def payoutRows(self, game_id: int = None, balances: dict = None, group_id: str = None):
        '''Ledger rows with each user's net payout for a game (one row per user, zero payouts skipped).
        balances: optional {user_id: balance} to use for the 10-point floor instead of the current balance.'''
        game = self.getGame(game_id)
        if not game or not game['winner'] or game['winner'].lower() == 'none':
            return []
        rows = []
        users_in_game = set(game['teams']['radiant'] + game['teams']['dire'] + [bet['user'] for bet in game['bets']])
        for user in sorted(users_in_game):
            if balances is not None and user in balances:
                balance = balances[user]
            else:
                balance = self.users.getPointsBalance(user, include_bets=False)
            payout = self.computeUserPayout(user, game['id'], balance, self.users.getUserPerks(user))
            rows.append(self.users.ledger.row(user, payout, 'game_payout', game_id=game['id'], group_id=group_id))
        return [r for r in rows if r['delta'] != 0]

    def setWinner(self, winning_team: str, game_id: int = None, comment: str = ''):
        game = self.getGame(game_id)
        if not game:
            return "Can't set winner. No ongoing game or invalid Game ID."
        if winning_team.lower() not in ['radiant','dire','none']:
            return f"{winning_team} isn't a valid winner ffs, use either Radiant, Dire or None"
        if game['winner']:
            return f"Game {game['id']} already has winner {game['winner']}, use /changewinner instead"
        game['odds'] = self.getGameOdds(game_id)
        game['winner'] = winning_team.capitalize()
        game['ended'] = datetime.datetime.now().strftime(date_format)
        game.update({'comment': comment.capitalize()})
        victory_text = self.showGame(game_id)
        if winning_team.lower() != 'none':
            for user, score in self.computeScoreChanges(game_id).items():
                self.users.addScore(user, score)
            # Payouts are computed before any of them is applied, so each uses the pre-game balance
            self.users.applyPointChanges(self.payoutRows(game_id), write=False)
            self.users.writeToJson()

        if game == self.current_game:
            self.game_list.append(game)
            self.current_game = None
            self.current_message_ptr = None

        self.writeToJson()
        return victory_text
    
    def changeWinner(self, game_id: int, winning_team: str):
        '''Changes the result of a finished game: reverses its earlier points and MMR changes,
        then applies the new result. Payouts use the users' current perks.'''
        game = self.getGame(game_id)
        if not game or game == self.current_game:
            return f"No finished game with id {game_id} found"
        winning_team = winning_team.capitalize()
        if winning_team not in ['Radiant', 'Dire', 'None']:
            return f"{winning_team} isn't a valid winner, use Radiant, Dire or None"
        old_winner = game['winner']
        if old_winner == winning_team:
            return f"Game {game['id']} already has winner {winning_team}"

        group_id = newGroupId(f"changewinner-{game['id']}")
        # Undo the old result: points from the ledger (net of earlier changes to this game), and MMR/stats
        reversal = [self.users.ledger.row(user, -net, 'reversal', game_id=game['id'], group_id=group_id,
                                          note=f"Winner changed from {old_winner} to {winning_team}")
                    for user, net in self.users.ledger.gameNetChanges(game['id']).items() if net != 0]
        if old_winner and old_winner.lower() != 'none':
            for user, score in self.computeScoreChanges(game['id']).items():
                self.users.removeScore(user, score)

        # Apply the new result, using balances as they are after the reversal for the 10-point floor
        game['winner'] = winning_team
        payouts = []
        if winning_team != 'None':
            balances = {u['id']: u['points'] for u in self.users.user_list}
            for r in reversal:
                balances[r['user_id']] = balances.get(r['user_id'], 0) + r['delta']
            payouts = self.payoutRows(game['id'], balances=balances, group_id=group_id)
            for user, score in self.computeScoreChanges(game['id']).items():
                self.users.addScore(user, score)

        self.users.applyPointChanges(reversal + payouts, write=False)
        self.users.writeToJson()
        self.writeToJson()
        return self.showGame(game['id'])

    # def getStreaks(self, discord_id: int):
    #     records = {
    #         'games_won': 0,
    #         'games_lost': 0,
    #         'bets_won': 0,
    #         'bets_lost': 0,
    #         'biggest_bet_won': 0,
    #         'biggest_bet_lost': 0,
    #     }
    #     current = dict(records)
    #     key = ''
    #     for game in self.getCompletedGames():
    #         for team, players in game['teams'].items():
    #             if discord_id in players:
    #                 old_key = key
    #                 key = 'games_won' if game['winner'] == team else 'games_lost'
    #                 if old_key != key:
    #                     records[key] = max(current[key], records[key])
    #                     current[key] = 1
    #                 else:
    #                     current[key] += 1
    #                 continue
    #         mixed_bet = False
    #         player_bets = [b for b in game['bets'] if b['user'] == discord_id]
    #         for i, bet in enumerate(player_bets):
    #             if bet['bet_team'] != player_bets[0]['bet_team']:
    #                 mixed_bet = True
                
