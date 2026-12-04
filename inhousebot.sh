#!/bin/bash
pkill 'python'
nohup /home/felix/inhousebot/botvenv/bin/python /home/felix/inhousebot/bot.py >> /home/felix/inhousebot/botlog.log
