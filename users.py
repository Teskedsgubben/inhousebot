import os
import json
import datetime
from emojis import emojis
from ledger import newGroupId

medals = {
    'herald': '<:Herald:843856608353845269>',
    'guardian': '<:Guardian:843856608831995964>',
    'crusader': '<:Crusader:843856608471941173>',
    'archon': '<:Archon:843856608815087626>',
    'legend': '<:Legend:843856608785858601>',
    'ancient': '<:Ancient:843856608882589747>',
    'divine': '<:Divine:843856608609828865>',
    'immortal': '<:Immortal:843856609477787719>'
}

class userTable:
    def __init__(self, filename: str = None, game_manager = None, ledger = None):
        '''ledger: a ledger.Ledger. It is the source of truth for points; user['points'] is a cached copy.'''
        self.filename = filename
        self.game_manager = game_manager
        self.ledger = ledger
        if self.filename:
            self.loadFromJson()
        else:
            self.user_list = []

    def loadFromJson(self):
        # Only a missing file means 'start empty'. A corrupt file must stop the bot,
        # otherwise the next write would replace the real data with an empty list.
        try:
            with open(self.filename) as input:
                self.user_list = json.load(input)
                for user in self.user_list:
                    if 'other_ids' in user.keys():
                        del user['other_ids']
                    if 'perks' not in user.keys():
                        user.update({'perks': []})
                    elif type(user['perks']) == dict:
                        user['perks'] = list(user['perks'].keys())
        except FileNotFoundError:
            self.user_list = []
            print(f"No user json found at: {self.filename}")
    
    def writeToJson(self):
        # Write to a temp file and swap it in, so a crash mid-write never leaves a truncated file
        try:
            tmp = self.filename + '.tmp'
            with open(tmp, 'w') as output:
                json.dump(self.user_list, output)
            os.replace(tmp, self.filename)
        except Exception as e:
            print(f"Failed to write json to: {self.filename} ({e})")

    def getBlankUser(self):
        return {
            "id": None,
            "name": None,
            "joined": None,
            "points": 100,
            "mmr": 3000,
            "perks": [],
            "stats": {
                "wins": 0,
                "losses": 0
            }
        }
    
    def setGameManager(self, game_manager):
        self.game_manager = game_manager

    def getUser(self, discord_id):
        user = [user for user in self.user_list if user["id"] == discord_id]
        if not user:
            return None
        return user[0]
    
    def getUserFromName(self, name:str):
        user = [user for user in self.user_list if user["name"] == name]
        if not user:
            return None
        return user[0]
    
    def getUserMMR(self, discord_id):
        user = self.getUser(discord_id)
        if not user:
            return None
        return int(user['mmr'])
    
    def getUserPerks(self, discord_id):
        user = self.getUser(discord_id)
        if not user:
            return []
        return user['perks']
    
    def hasPerk(self, discord_id, perk_name):
        '''Returns True if the user has specified perk, otherwise False'''
        user = self.getUser(discord_id)
        if not user:
            return False
        return perk_name in user['perks']
    
    def getAllUserIds(self):
        return [user['id'] for user in self.user_list]
    
    def getName(self, discord_id):
        user = self.getUser(discord_id)
        if not user:
            return '- Unknown plebian -'
        return user['name']
    
    def isUser(self, discord_id):
        users = [user["id"] for user in self.user_list]
        if discord_id in users:
            return True
        return False

    def getPointsBalance(self, discord_id, include_bets = True):
        user = self.getUser(discord_id)
        if not user:
            return 0
        return user['points'] - include_bets*self.game_manager.getTotalBetValue(discord_id)

    def getUserByCustomId(self, id_type: str, id):
        if not self.checkValidType(id_type):
            return None
        user = [user for user in self.user_list if id in user["other_ids"][id_type]]
        if not user:
            return None
        return user[0]
    
    def getUserByName(self, name: str, return_only_id: bool = False):
        user = [user for user in self.user_list if name == user['name']]
        if not user:
            return None
        if return_only_id:
            return user[0]['id']
        else:
            return user[0]
    
    # Stats
    def showUser(self, discord_id):
        message = ""
        user = self.getUser(discord_id)
        if not user:
            return "Bruh, you ain't even registered..."
        message += f"```Showing summary for discord id {user['id']}```\n"
        
        w = user['stats']['wins'];   l = user['stats']['losses']
        wr = 0 if w+l == 0 else round(100*w/(w+l))
        mmr = user['mmr'] if w+l >= 10 else f"Uncalibrated ({10-w-l} games left)"
        medal = emojis.medal(ratio=self.getScoreRank(discord_id))

        message += f"# {medal} {user['name']}\n" 
        message += f"## {emojis.getEmoji('points')} Points: **{user['points']}**\n\n"
        message += f">>> Joined on: **{user['joined']}**\n"
        message += f"Inhouse MMR: **{mmr}**\n"
        message += f"Lifetime games: **{w+l}**\n"
        message += f"Lifetime winrate: **{wr}%**\n"
        message += f"Unlocked perks: {len(user['perks'])}\n"
        for perk in user['perks']:
            message += f"- {perk.capitalize()}\n"

        
        return message
    
    # └ ┌ ┘ ┐ │ ─ ├ ┤ ┴ ┬ ┼
    # ╚ ╔ ╝ ╗ ║ ═ ╠ ╣ ╩ ╦ ╬ 
    def showAllUsers(self, sort_by: str = 'name'):
        message = f"```┌{20*'─'}─┬─{6*'─'}─┬─{5*'─'}─┬─{4*'─'}─┬─{5*'─'}┐\n"
        message += f"│{'{0:<20}'.format('Name')} │ {'{0:^6}'.format('Points')} │ {'{0:^5}'.format('Games')} │ {'{0:^4}'.format('WR')} │ {'{0:^5}'.format('MMR')}│\n"
        message += f"├{20*'─'}─┼─{6*'─'}─┼─{5*'─'}─┼─{4*'─'}─┼─{5*'─'}┤\n"
        user_list = list(self.user_list)
        
        # "id": None, "name": None, "joined": None, "points": 100, "mmr": 3000, "stats": {"wins": 0, "losses": 0}
        if sort_by.lower() == 'name':
            user_list.sort(key = lambda u : u['name'].lower())
        elif sort_by.lower() == 'mmr':
            user_list.sort(key = lambda u : u['mmr'], reverse=True)
        elif sort_by.lower() == 'games':
            user_list.sort(key = lambda u : u['wins']+u['losses'], reverse=True)
        elif sort_by.lower() == 'wins':
            user_list.sort(key = lambda u : u['wins'], reverse=True)
        elif sort_by.lower() == 'losses':
            user_list.sort(key = lambda u : u['losses'], reverse=True)
        elif sort_by.lower() == 'wr':
            user_list.sort(key = lambda u : u['wins']/(u['wins']+u['losses']), reverse=True)
        else:
            user_list.sort(key = lambda u : u['name'].lower())

        for user in user_list:
            w = user['stats']['wins']
            l = user['stats']['losses']
            wr = 0 if w+l == 0 else round(100*w/(w+l))
            message += f"│{'{0:<20}'.format(user['name'][:20])} │ {'{0:>6}'.format(user['points'])} │ {'{0:>5}'.format(w+l)} │ {'{0:>4}'.format(str(wr)+'%')} │ {'{0:>5}'.format(user['mmr'] if w+l>= 10 else '-')}│\n"
        message += f"└{20*'─'}─┴─{6*'─'}─┴─{5*'─'}─┴─{4*'─'}─┴─{5*'─'}┘```"
        return message



    def showScoreboard(self, discord_id = None, full = False):
        user_list = self.getScoreList()
        if not user_list:
            return "No players yet"
        message = f"# {emojis.getEmoji('dotahouse')} LEADERBOARD {emojis.getEmoji('points')}\n"
        # message += "──────────────\n"
        preview = 6
        length = len(user_list) if full else min(preview, len(user_list))
        for i in range(length):
            ratio = self.getScoreRank(user_list[i]['id'], user_list)
            name = user_list[i]['name'].replace('_','\\_').replace('*','\\*') 
            if discord_id is not None and user_list[i]['id'] == discord_id:
                name = f"**__{name}__**"
            message += f"{'## '*(ratio == 1.0)}{emojis.medal(ratio=ratio)} {i+1}. {name}: **{user_list[i]['points']}**\n"

        if not full and len(user_list) > preview:
            message += '`...`\n'
            i = len(user_list)-1
            message += f"{emojis.medal(ratio=0)} {i+1}. {user_list[i]['name']}: **{user_list[i]['points']}**\n"

        return message

    def getScoreList(self):
        user_list = list(self.user_list)
        user_list.sort(key = lambda u : u['points'], reverse=True)
        return user_list

    def getScoreRank(self, discord_id, user_list: list = None):
        if not user_list:
            user_list = self.getScoreList()
        if len(user_list) < 2:
            return 0
        user = self.getUser(discord_id)
        if not user:
            return 0
        
        max_p = user_list[0]['points']
        min_p = user_list[-1]['points']
        
        return round((user['points']-min_p)/(max_p-min_p),4)
    
    def banUser(self, discord_id, ban_type: str, remove: bool = False):
        user = self.getUser(discord_id)
        if not user:
            return f"Invalid user {discord_id}"
        ban_type =  ban_type.lower()
        ban_types = ["game_mgmt"]#,"commands","complete"]
        if ban_type not in ban_types:
            return f"Ban type {ban_type} is not in {ban_types}"
        
        if 'bans' not in user.keys():
            user.update({'bans': []})
        if remove:
            if ban_type in user['bans']:
                user['bans'].remove(ban_type)
                self.writeToJson()
                return f"Ban of type *{ban_type}* removed from user {discord_id} ({self.getName(discord_id)})"
            else:
                return f"User {discord_id} ({self.getName(discord_id)}) has no ban of type *{ban_type}*?"
        else:
            if ban_type in user['bans']:
                return f"User {discord_id} ({self.getName(discord_id)}) already has a ban of type *{ban_type}*?"
            else:
                user['bans'].append(ban_type)
                self.writeToJson()
                return f"Ban of type *{ban_type}* added to user {discord_id} ({self.getName(discord_id)})"

    def isBanned(self, discord_id, ban_type: str):
        user = self.getUser(discord_id)
        if not user:
            return False
        if 'bans' not in user.keys():
            return False
        return ban_type in user['bans']
        



    # Adders, Setters and Removers
    def addUser(self, discord_id, name = None):
        '''Adds a new user to the table based on their discord id. Other ids may be added by keyworded arguments.'''
        if self.getUser(discord_id):
            return f"Error: User with discord_id {discord_id} already exists. Se instructions to add other ids to your discord account."
        user = self.getBlankUser()
        user["id"] = discord_id
        user["name"] = str(discord_id) if not name else name
        user["joined"] = str(datetime.datetime.today().date())
        starting_points = user["points"]
        user["points"] = 0
        self.user_list.append(user)
        self.applyPointChanges([self.ledger.row(discord_id, starting_points, 'signup')])
        return f"Welcome {user['name']}, you are now registered. There's no turning back now..."
        
    def addScore(self, discord_id, score: int):
        user = self.getUser(discord_id)
        if not user:
            return
        w = user['stats']['wins'];   l = user['stats']['losses']
        mmr_delta = score * (25 + (w+l < 10)*(10-w-l)*25)
        user['mmr'] = round(user['mmr'] + mmr_delta)
        if score == 1:
            user['stats']['wins'] += 1
        elif score == -1:
            user['stats']['losses'] += 1
    
    def removeScore(self, discord_id, score: int):
        '''Undoes addScore. The calibration bonus is recomputed from the games count after the undo,
        which is exact if this was the user's latest game and approximate for older games.'''
        user = self.getUser(discord_id)
        if not user:
            return
        if score == 1 and user['stats']['wins'] > 0:
            user['stats']['wins'] -= 1
        elif score == -1 and user['stats']['losses'] > 0:
            user['stats']['losses'] -= 1
        w = user['stats']['wins'];   l = user['stats']['losses']
        mmr_delta = score * (25 + (w+l < 10)*(10-w-l)*25)
        user['mmr'] = round(user['mmr'] - mmr_delta)

    # ----- Points: every change goes through applyPointChanges -----
    def applyPointChanges(self, rows: list, write: bool = True):
        '''Writes ledger rows (one transaction) and then updates the cached user['points'].
        The ledger is committed first: if the bot dies before users.json is written,
        syncWithLedger repairs the cache on the next start.'''
        written = self.ledger.append_many(rows)
        for row in written:
            user = self.getUser(row['user_id'])
            if user:
                user['points'] += row['delta']
        if write:
            self.writeToJson()
        return written

    def syncWithLedger(self):
        '''Startup check: the cached user['points'] must equal the ledger sum.
        Mismatches are logged and the cache is overwritten with the ledger value.'''
        if self.ledger.count() == 0 and any(u['points'] for u in self.user_list):
            raise RuntimeError("The points ledger is empty but users have points. Run migrate_ledger.py first.")
        balances = self.ledger.balances()
        mismatches = []
        for user in self.user_list:
            ledger_points = balances.get(user['id'], 0)
            if user['points'] != ledger_points:
                mismatches.append((user['id'], user['name'], user['points'], ledger_points))
                user['points'] = ledger_points
        if mismatches:
            for m in mismatches:
                print(f"Points cache mismatch for {m[0]} ({m[1]}): users.json had {m[2]}, ledger has {m[3]}. Using ledger.")
            self.writeToJson()
        print(f"Points ledger check: {len(self.user_list)} users, {len(mismatches)} mismatches")
        return mismatches

    def tipUser(self, source_user, target_user, tip_value):
        if not self.isUser(source_user) or not self.isUser(target_user):
            return f"Couldn't locate users for tipping"

        if tip_value > -10+self.getPointsBalance(source_user, include_bets=True):
            return f"You're trying to tip more than you can afford, you can't tip below 10 points..."

        group_id = newGroupId('tip')
        self.applyPointChanges([
            self.ledger.row(source_user, -tip_value, 'tip_sent', ref=target_user, group_id=group_id),
            self.ledger.row(target_user, tip_value, 'tip_received', ref=source_user, group_id=group_id),
        ])
        return f"**{self.getName(source_user)}** tipped **{self.getName(target_user)}** with **{tip_value}** points!"


    def getAllPerks(self):
        return {
            'win-win': {
                'cost': 1500,
                'desc': "Losses also give +10 points"
            },
            'cheerleader': {
                'cost': 2000,
                'desc': "Spectator bets give 50% win/loss points *(for bets above 10 on 1 team)*"
            },
            'inflation': {
                'cost': 3000,
                'desc': "Wins give an additional +20 points"
            },
            'hedged': {
                'cost': 5000,
                'desc': "Lost bets return 10% of the points"
            },
            'midas': {
                'cost': 5000,
                'desc': "Gives 5% increase to bet winnings *(does not work with random bets)*"
            }
        }

    def addPerk(self, discord_id, perk_name):
        user = self.getUser(discord_id)
        if not user:
            return "Couldn't add perk, not registered or something?"
        perk_name = perk_name.lower()
        if perk_name not in self.getAllPerks().keys():
            return f"**{perk_name.capitalize()}** is not a valid perk"
        
        perk = self.getAllPerks()[perk_name]
        if perk['cost'] > self.getPointsBalance(discord_id,include_bets=True):
            return f"You're too poor for this perk, you need another {perk['cost'] - self.getPointsBalance(discord_id,include_bets=True)} points to unlock {perk_name.capitalize()}."
        
        if perk_name in user['perks']:
            return f"{self.getName(discord_id)} already has {perk_name.capitalize()}."

        self.applyPointChanges([self.ledger.row(discord_id, -perk['cost'], 'perk_purchase', ref=perk_name)], write=False)
        user['perks'].append(perk_name)
        self.writeToJson()
        return f"{self.getName(discord_id)} successfully unlocked the {perk_name.capitalize()} perk!"

    def setName(self, discord_id, name: str):
        user = self.getUser(discord_id)
        if not user:
            return f"No account found for discord_id {discord_id}"
        if self.getUserByName(name) is not None:
            return f"The name {name} is already taken... gosh darn it"
        user["name"] = name
        self.writeToJson()
        return f"The name {name} is now associated with your account."
        

if __name__ == "__main__":
    users = userTable(filename = 'users.json')
    name = 'Feediot player'
    print(f"ID of {name} is: {users.getUserFromName('Feediot player')}")

