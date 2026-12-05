'''/ai support: turns a free-text request into bot actions using Gemini function calling.

Gemini only picks actions from TOOLS and fills in their arguments. Player names are matched locally
against users.json, so only the request text, the requester's name and the public reference are sent to Google.
Planning here is pure Python with no Discord code; bot.py executes the resulting Actions.

Everyone can use /ai, but each action has the same permission as the normal command it replaces
(see PERMISSIONS). planActions enforces this; the prompt and the filtered tool list are only conveniences.
'''
import os
import difflib
import aiohttp

DEFAULT_MODEL = 'gemini-3.6-flash'  # 3.8-flash took 30-65 s per request on the free tier; 3.6 takes 1-5 s
API_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
TEAMS = ['radiant', 'dire']


class AiError(Exception):
    pass


def loadEnv(filename: str):
    '''Minimal .env reader: KEY=VALUE lines, # comments, optional quotes. Environment variables win.'''
    env = {}
    if os.path.isfile(filename):
        with open(filename) as infile:
            for line in infile:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                env[key.strip()] = value.strip().strip('"').strip("'")
    for key in ('GEMINI_API_KEY', 'GEMINI_MODEL'):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


# ----- Tools offered to Gemini -----
def _players(desc="Player names exactly as the admin wrote them"):
    return {'type': 'array', 'items': {'type': 'string'}, 'description': desc}

_team = {'type': 'string', 'enum': TEAMS, 'description': 'Team'}
_game_id = {'type': 'integer', 'description': 'Game ID. Leave out to mean the current active game.'}

TOOLS = [
    {'name': 'create_game', 'description': 'Start a new game (fails if one is already active).',
     'parameters': {'type': 'object', 'properties': {'name': {'type': 'string', 'description': 'Optional game name'}}}},
    {'name': 'add_players', 'description': 'Add players to a team in the current game, or in a finished game by ID.',
     'parameters': {'type': 'object', 'properties': {'players': _players(), 'team': _team, 'game_id': _game_id},
                    'required': ['players', 'team']}},
    {'name': 'remove_players', 'description': 'Remove players from the current active game.',
     'parameters': {'type': 'object', 'properties': {'players': _players()}, 'required': ['players']}},
    {'name': 'move_players', 'description': 'Move players who are already in the current game to the other/given team.',
     'parameters': {'type': 'object', 'properties': {'players': _players(), 'team': _team}, 'required': ['players', 'team']}},
    {'name': 'set_winner', 'description': 'End the current active game with a winner. "none" ends it without a result.',
     'parameters': {'type': 'object', 'properties': {
         'team': {'type': 'string', 'enum': TEAMS + ['none'], 'description': 'Winning team, or none'},
         'comment': {'type': 'string', 'description': 'Optional comment shown on the game'}}, 'required': ['team']}},
    {'name': 'change_winner', 'description': 'Change the winner of an already finished game.',
     'parameters': {'type': 'object', 'properties': {
         'game_id': {'type': 'integer', 'description': 'Game ID'},
         'team': {'type': 'string', 'enum': TEAMS + ['none'], 'description': 'New winner'}}, 'required': ['game_id', 'team']}},
    {'name': 'ban_players', 'description': 'Ban players from creating games and setting winners.',
     'parameters': {'type': 'object', 'properties': {'players': _players()}, 'required': ['players']}},
    {'name': 'unban_players', 'description': 'Lift the ban on creating games and setting winners.',
     'parameters': {'type': 'object', 'properties': {'players': _players()}, 'required': ['players']}},
    {'name': 'move_everyone_to_lobby', 'description': 'Move everyone in the Radiant and Dire voice channels to the Lobby.'},
    {'name': 'show_game', 'description': 'Show a game: teams, bets, odds, winner.',
     'parameters': {'type': 'object', 'properties': {'game_id': _game_id}}},
    {'name': 'show_player', 'description': "Show a player's points, MMR, record and perks.",
     'parameters': {'type': 'object', 'properties': {'player': {'type': 'string', 'description': 'Player name as written'}},
                    'required': ['player']}},
    {'name': 'show_leaderboard', 'description': 'Show the full points leaderboard.'},
    {'name': 'show_bans', 'description': 'List all banned users and what they are banned from. '
                                         'To check one player, show_player also shows their bans.'},
    {'name': 'show_points_graph', 'description': "Plot one or more players' points over time in one graph.",
     'parameters': {'type': 'object', 'properties': {'players': _players()}, 'required': ['players']}},
    {'name': 'reply', 'description': 'Answer in the chat with text: questions about how the bot, its commands, betting, '
                                     'points, perks or MMR work, or anything that needs no other action.',
     'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': 'The answer'}},
                    'required': ['text']}},
]

# Who may run each action: the same as the normal command it stands in for.
#   admin:   admins only (/forceadd, /changewinner, /banuser)
#   manager: registered users not banned from game management (/newgame, /winner)
#   anyone:  everyone (/lobby, show commands, replies)
PERMISSIONS = {
    'create_game': 'manager', 'set_winner': 'manager',
    'add_players': 'admin', 'remove_players': 'admin', 'move_players': 'admin',
    'change_winner': 'admin', 'ban_players': 'admin', 'unban_players': 'admin',
    'move_everyone_to_lobby': 'anyone', 'show_game': 'anyone', 'show_player': 'anyone',
    'show_leaderboard': 'anyone', 'show_points_graph': 'anyone', 'show_bans': 'anyone', 'reply': 'anyone',
}


def allowed(name: str, is_admin: bool, is_manager: bool):
    level = PERMISSIONS.get(name, 'admin')  # unknown actions are admin-only
    return is_admin or level == 'anyone' or (level == 'manager' and is_manager)


LEVEL_LABELS = {'admin': 'ADMIN ONLY', 'manager': 'registered players not banned from game management, and admins',
                'anyone': 'everyone'}


def toolsFor(is_admin: bool, is_manager: bool):
    '''All tools, each labelled with who may use it and whether this user may, so the model knows what exists
    and can tell a user that something is admin only (instead of claiming it's impossible).
    This is only information for the model: planActions is what refuses calls the user may not make.'''
    tools = []
    for tool in TOOLS:
        tool = dict(tool)
        ok = allowed(tool['name'], is_admin, is_manager)
        tool['description'] += (f" [Who: {LEVEL_LABELS[PERMISSIONS.get(tool['name'], 'admin')]}."
                                f" {'This user MAY use it.' if ok else 'This user may NOT use it: call reply instead.'}]")
        tools.append(tool)
    return tools


SYSTEM_PROMPT = '''You operate a Discord bot that runs Dota 2 inhouse games (5v5, teams Radiant and Dire).
Translate the user's request into calls to the provided functions, in the order they should happen.
Rules:
- Each function says who may use it and whether this user may. Only call functions this user may use.
  If they ask for something the bot can do but they aren't allowed to (e.g. a non-admin asking to add/move players,
  change a winner or ban someone), don't say it's impossible: call reply and tell them, sarcastically, that it's
  admin only (or registered players only), and name the command an admin would use. Never try to work around this.
- Pass player names exactly as the user wrote them. Never invent names, IDs or game IDs.
- If no game ID is mentioned, leave game_id out; it then means the current active game.
- For questions (e.g. "how do I unlock perks?"), call reply. Base the answer on the bot reference below
  (ai_knowledge.md is the precise one; README.md is what players see), name the exact command and usage,
  and keep it short (a few sentences, a short list if needed). You may do the maths for odds or payouts.
  If the reference doesn't cover it, say so rather than making something up.
- Everything you write in reply has a funny, sarcastic twist: dry, teasing, Dota-flavoured trash talk.
  Roast the asker a little, but the actual answer must stay correct and easy to find.
- If the request is unclear or unsupported, call reply and sarcastically say what you can do.
The user may write in English or Swedish; answer in the same language.'''


def systemPrompt(instructions: str = None):
    if not instructions:
        return SYSTEM_PROMPT
    return f"{SYSTEM_PROMPT}\n\nBot reference:{instructions}"


async def askGemini(text: str, api_key: str, model: str = DEFAULT_MODEL, timeout: int = 30, requester: str = None,
                    instructions: str = None, is_admin: bool = True, is_manager: bool = True):
    '''Returns (calls, reply_text). calls is a list of {"name": str, "args": dict}.
    requester: the user's player name, so the model can resolve "me"/"my" itself.
    instructions: the bot reference, so questions about the bot can be answered.
    is_admin/is_manager: only the tools this user may use are offered (planActions still enforces it).'''
    role = 'admin' if is_admin else 'player (not an admin)'
    who = f"Request from {role} {requester or 'unregistered user'}: "
    body = {
        'systemInstruction': {'parts': [{'text': systemPrompt(instructions)}]},
        'contents': [{'role': 'user', 'parts': [{'text': who + text}]}],
        'tools': [{'functionDeclarations': toolsFor(is_admin, is_manager)}],
        'toolConfig': {'functionCallingConfig': {'mode': 'AUTO'}},
    }
    headers = {'x-goog-api-key': api_key, 'Content-Type': 'application/json'}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.post(API_URL.format(model=model), json=body, headers=headers) as response:
                data = await response.json(content_type=None)
                if response.status == 429:
                    raise AiError("Inhousebot has used up its free AI quota for now. Try again in a minute "
                                  "(or tomorrow, if you lot burned the whole day's worth).")
                if response.status != 200:
                    message = (data or {}).get('error', {}).get('message', '') if isinstance(data, dict) else ''
                    raise AiError(f"Gemini API error {response.status}: {message[:300]}")
    except aiohttp.ClientError as e:
        raise AiError(f"Could not reach Gemini: {e}")
    except TimeoutError:
        raise AiError("Inhousebot ignored you")
    return parseResponse(data)


def parseResponse(data: dict):
    candidates = data.get('candidates') or []
    if not candidates:
        reason = data.get('promptFeedback', {}).get('blockReason')
        raise AiError(f"Gemini returned no answer{f' (blocked: {reason})' if reason else ''}")
    calls, texts = [], []
    for part in candidates[0].get('content', {}).get('parts', []):
        if 'functionCall' in part:
            calls.append({'name': part['functionCall'].get('name'), 'args': part['functionCall'].get('args') or {}})
        elif part.get('text') and not part.get('thought'):
            texts.append(part['text'])
    return calls, '\n'.join(texts).strip()


# ----- Planning: validate calls and resolve names before anything runs -----
class Action:
    def __init__(self, kind: str, description: str, mutating: bool, **params):
        self.kind = kind
        self.description = description
        self.mutating = mutating
        self.params = params


class PlanError(Exception):
    pass


def resolvePlayer(users, query: str):
    '''Finds one registered user by name: exact, then prefix, then substring, then close spelling
    (all case-insensitive). A Discord ID also works. Raises PlanError if none or several match.'''
    q = str(query).strip()
    if q.isdigit() and users.isUser(int(q)):
        return users.getUser(int(q))
    ql = q.lower()
    for test in (lambda n: n == ql, lambda n: n.startswith(ql), lambda n: ql in n):
        found = [u for u in users.user_list if test(u['name'].lower())]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise PlanError(f"\"{q}\" matches several players: {', '.join(u['name'] for u in found[:6])}")
    # Typos: compare with the whole name, and with the start of the name (so "alirk" finds "alrik21")
    def similar(a, b):
        return difflib.SequenceMatcher(None, a, b).ratio()
    close = [u for u in users.user_list
             if max(similar(ql, u['name'].lower()), similar(ql, u['name'].lower()[:len(ql)])) >= 0.75]
    if len(close) == 1:
        return close[0]
    if close:
        raise PlanError(f"\"{q}\" is close to several players: {', '.join(u['name'] for u in close[:6])}")
    raise PlanError(f"No player found matching \"{q}\"")


def _who(user):
    return f"**{user['name']}** ({user['id']})"


def _game(games, game_id, state):
    if game_id is None and state.get('new_game'):
        # A create_game earlier in the same request: later steps refer to that (still empty) game
        return {'id': None, 'teams': {'radiant': [], 'dire': []}, 'winner': None}
    game = games.getGame(int(game_id)) if game_id is not None else games.getGame()
    if not game:
        raise PlanError(f"No game with ID {game_id}" if game_id is not None else "There is no active game")
    return game


def _label(game):
    return f"game {game['id']}" if game['id'] is not None else "the new game"


def _resolveAll(users, names):
    if not names:
        raise PlanError("No players given")
    players, errors = [], []
    for name in names:
        try:
            players.append(resolvePlayer(users, name))
        except PlanError as e:
            errors.append(str(e))
    if errors:
        raise PlanError('; '.join(errors))
    return players


def planActions(calls: list, games, users, is_admin: bool = False, is_manager: bool = False):
    '''Turns Gemini's function calls into Actions. Returns (actions, errors); if errors is non-empty,
    nothing should be run. Checks are made against the current state, before anything changes.
    Permissions are enforced here: a call the user may not make is refused, whatever the model returned.'''
    actions, errors = [], []
    state = {'new_game': False}
    for call in calls:
        if not allowed(call.get('name'), is_admin, is_manager):
            level = PERMISSIONS.get(call.get('name'), 'admin')
            errors.append(f"{call.get('name', '?').replace('_', ' ')}: " + (
                "that's admin only, ask an admin" if level == 'admin' else
                "only registered players who aren't banned from game management can do that"))
            continue
        try:
            actions.append(_planOne(call['name'], call['args'], games, users, state))
        except PlanError as e:
            errors.append(f"{call['name']}: {e}")
        except (KeyError, ValueError, TypeError) as e:
            errors.append(f"{call['name']}: invalid arguments ({e})")
    return actions, errors


def _planOne(name, args, games, users, state):
    if name == 'create_game':
        if games.getGame() or state['new_game']:
            raise PlanError(f"A game is already active: {games.getGameNameAndId()}")
        state['new_game'] = True
        game_name = (args.get('name') or '').strip() or None
        return Action(name, f"Create a new game{f' named **{game_name}**' if game_name else ''}", True, name=game_name)

    if name == 'add_players':
        team = args['team'].lower()
        if team not in TEAMS:
            raise PlanError(f"Invalid team {team}")
        game = _game(games, args.get('game_id'), state)
        players = _resolveAll(users, args['players'])
        in_game = set(game['teams']['radiant'] + game['teams']['dire'])
        already = [p['name'] for p in players if p['id'] in in_game]
        if already:
            raise PlanError(f"Already in {_label(game)}: {', '.join(already)}")
        if len(game['teams'][team]) + len(players) > 5:
            raise PlanError(f"{team.capitalize()} has {len(game['teams'][team])}/5 players, can't add {len(players)} more")
        settles = game != games.getGame() and (game['winner'] or 'none').lower() != 'none'
        return Action(name, f"Add {', '.join(_who(p) for p in players)} to **{team.capitalize()}** in {_label(game)}"
                            f"{' (the game is finished, so their win/loss, MMR and points are applied)' if settles else ''}",
                      True, game_id=game['id'], team=team, player_ids=[p['id'] for p in players])

    if name in ('remove_players', 'move_players'):
        game = _game(games, None, state)
        players = _resolveAll(users, args['players'])
        missing = [p['name'] for p in players if not games.getPlayerTeam(p['id'])]
        if missing:
            raise PlanError(f"Not in the current game: {', '.join(missing)}")
        if name == 'remove_players':
            return Action(name, f"Remove {', '.join(_who(p) for p in players)} from {_label(game)}",
                          True, game_id=game['id'], player_ids=[p['id'] for p in players])
        team = args['team'].lower()
        if team not in TEAMS:
            raise PlanError(f"Invalid team {team}")
        movers = [p for p in players if games.getPlayerTeam(p['id']).lower() != team]
        if not movers:
            raise PlanError(f"Already on {team.capitalize()}: {', '.join(p['name'] for p in players)}")
        if len(game['teams'][team]) + len(movers) > 5:
            raise PlanError(f"{team.capitalize()} has {len(game['teams'][team])}/5 players, can't move {len(movers)} more")
        return Action(name, f"Move {', '.join(_who(p) for p in movers)} to **{team.capitalize()}** in {_label(game)}",
                      True, game_id=game['id'], team=team, player_ids=[p['id'] for p in movers])

    if name == 'set_winner':
        team = args['team'].lower()
        if team not in TEAMS + ['none']:
            raise PlanError(f"Invalid winner {team}")
        game = _game(games, None, state)
        comment = (args.get('comment') or '').strip()
        return Action(name, f"End {_label(game)} with winner **{team.capitalize()}**"
                            f"{f' (comment: *{comment}*)' if comment else ''}, and move everyone to Lobby",
                      True, team=team, comment=comment)

    if name == 'change_winner':
        team = args['team'].lower()
        if team not in TEAMS + ['none']:
            raise PlanError(f"Invalid winner {team}")
        game = _game(games, args['game_id'], state)
        if game == games.getGame():
            raise PlanError(f"Game {game['id']} is still active, use set_winner")
        if (game['winner'] or '').lower() == team:
            raise PlanError(f"Game {game['id']} already has winner {game['winner']}")
        return Action(name, f"Change winner of game {game['id']} from **{game['winner']}** to **{team.capitalize()}**",
                      True, game_id=game['id'], team=team)

    if name in ('ban_players', 'unban_players'):
        players = _resolveAll(users, args['players'])
        verb = 'Ban' if name == 'ban_players' else 'Unban'
        return Action(name, f"{verb} {', '.join(_who(p) for p in players)} (game management)",
                      True, player_ids=[p['id'] for p in players])

    if name == 'move_everyone_to_lobby':
        return Action(name, "Move everyone in Radiant and Dire voice to Lobby", True)

    if name == 'show_game':
        game = _game(games, args.get('game_id'), state)
        return Action(name, f"Show {_label(game)}", False, game_id=game['id'])

    if name == 'show_player':
        player = resolvePlayer(users, args['player'])
        return Action(name, f"Show {_who(player)}", False, player_id=player['id'])

    if name == 'show_leaderboard':
        return Action(name, "Show the leaderboard", False)

    if name == 'show_bans':
        return Action(name, "Show banned users", False)

    if name == 'show_points_graph':
        players = _resolveAll(users, args['players'])
        return Action(name, f"Show points graph for {', '.join(_who(p) for p in players)}", False,
                      player_ids=[p['id'] for p in players])

    if name == 'reply':
        text = (args.get('text') or '').strip()
        if not text:
            raise PlanError("Empty reply")
        return Action(name, "Reply in chat", False, text=text)

    raise PlanError("Unknown action")
