# Developer instructions

## Setup

Create a python venv, google it if you're a noob.

In VS Code, navigate to *View -> Command palett -> Python: Select Interpreter*.

Choose the venv python executable from the menu.

Install dependencies in the venv:

`botvenv/bin/python -m pip install -r requirements.txt`

Secrets (not in git): `creds.json` with `{"token": "..."}` for Discord, and `.env` with `GEMINI_API_KEY=...` for `/ai`.

You can now start the bot by running bot.py and can use `Ctrl + C` to end it. On the Pi, use the service instead (see below).

## Managing the bot

On the Pi the bot runs as the systemd service `inhousebot` (starts at boot, restarts on crashes).

- Restart after code changes: `sudo systemctl restart inhousebot`. Check #games first: an open game is lost on restart.
- Status: `systemctl status inhousebot`
- Stop / start: `sudo systemctl stop inhousebot` / `sudo systemctl start inhousebot`
- Logs: `journalctl -u inhousebot` (errors) and `botlog.log` (prints)

Don't start it by hand with `./inhousebot.sh &` or kill it with `kill`: the script runs `pkill python`, and systemd may then start a second copy.
