import datetime
import matplotlib
matplotlib.use('Agg')  # no display on the Pi
import matplotlib.pyplot as plt


def getPointsHistory(ledger, discord_id):
    '''Returns (times, balances): the user's balance after each ledger row'''
    times, balances, total = [], [], 0
    for row in ledger.history(discord_id):
        total += row['delta']
        times.append(datetime.datetime.fromisoformat(row['ts']))
        balances.append(total)
    return times, balances


def createPointsGraph(users, players, filename):
    for p in players:
        times, balances = getPointsHistory(users.ledger, p)
        plt.step(times, balances, '.-', where='post')
    plt.ylim(0, None)
    plt.title(f"{users.getName(players[0])}'s points over time")
    plt.legend([users.getName(p) for p in players])
    plt.xlabel('Date')
    plt.ylabel('Points Balance')
    plt.gcf().autofmt_xdate()
    plt.savefig(filename)
    plt.clf()
