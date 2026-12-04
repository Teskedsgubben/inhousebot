'''One-off migration: builds the points ledger (inhouse.db) from games.json, transactions.csv and users.json.

The current balances in users.json are the source of truth. History is replayed per user in time order,
and a single migration_reconcile row per user closes any gap, so every ledger sum equals users.json.
The data files are only read, never written.

Usage:
    python migrate_ledger.py [--data-dir DIR] [--db PATH] [--write]

Without --write it is a dry run: everything is built in an in-memory database and only the report is printed.
'''
import os
import sys
import csv
import json
import argparse
import datetime
from collections import Counter

from ledger import Ledger, now
from users import userTable
from games import gameManager


def parseGameTime(created: str):
    return datetime.datetime.strptime(created, '%Y-%m-%d %H:%M')


def parseTxTime(date_time: str):
    return datetime.datetime.fromisoformat(date_time)


def iso(dt: datetime.datetime):
    return dt.isoformat(timespec='seconds')


def loadTransactions(path):
    if not os.path.isfile(path):
        return []
    with open(path) as infile:
        rows = list(csv.DictReader(infile))
    for i, t in enumerate(rows):
        t['index'] = i
        t['time'] = parseTxTime(t['date_time'])
        t['cost'] = int(t['cost'])
    return rows


def buildRows(users: userTable, games: gameManager, transactions: list, migration_ts: str):
    '''Returns (rows, report). Rows are in insertion order: per user, in time order.'''
    completed = sorted([g for g in games.getAllGames() if g['winner'] and g['winner'].lower() != 'none'],
                       key=lambda g: g['id'])
    rows = []
    report = {'reconciled': [], 'unknown_tx_users': set()}
    known = set(users.getAllUserIds())
    for t in transactions:
        for uid in [t['user']] + ([t['item_spec']] if t['item_type'] == 'tip' else []):
            if int(uid) not in known:
                report['unknown_tx_users'].add(uid)

    for user in users.user_list:
        uid = user['id']
        # Events: (time, order, kind, payload). At equal times a transaction comes before a game,
        # matching the old plotter rule "spends made at or before a game's creation apply before it".
        events = []
        for g in completed:
            involved = set(g['teams']['radiant'] + g['teams']['dire'] + [b['user'] for b in g['bets']])
            if uid in involved:
                events.append((parseGameTime(g['created']), 1, 'game', g))
        for t in transactions:
            if t['user'] == str(uid) or (t['item_type'] == 'tip' and t['item_spec'] == str(uid)):
                events.append((t['time'], 0, 'tx', t))
        events.sort(key=lambda e: (e[0], e[1], e[3]['id'] if e[2] == 'game' else e[3]['index']))

        joined = datetime.datetime.strptime(user['joined'], '%Y-%m-%d')
        signup_time = min([joined] + [e[0] for e in events])
        balance = 100
        perks = []
        user_rows = [Ledger.row(uid, 100, 'signup', ts=iso(signup_time), source='backfill')]

        for time, _, kind, item in events:
            if kind == 'game':
                payout = games.computeUserPayout(uid, item['id'], balance, perks)
                if payout:
                    user_rows.append(Ledger.row(uid, payout, 'game_payout', game_id=item['id'],
                                                ts=iso(time), source='backfill'))
                    balance += payout
            elif item['item_type'] == 'perk':
                user_rows.append(Ledger.row(uid, -item['cost'], 'perk_purchase', ref=item['item_spec'],
                                            ts=iso(time), source='backfill'))
                perks.append(item['item_spec'])
                balance -= item['cost']
            elif item['item_type'] == 'tip':
                group_id = f"tip-backfill-{item['index']}"
                if item['user'] == str(uid):
                    user_rows.append(Ledger.row(uid, -item['cost'], 'tip_sent', ref=item['item_spec'],
                                                group_id=group_id, ts=iso(time), source='backfill'))
                    balance -= item['cost']
                else:
                    user_rows.append(Ledger.row(uid, item['cost'], 'tip_received', ref=item['user'],
                                                group_id=group_id, ts=iso(time), source='backfill'))
                    balance += item['cost']

        diff = user['points'] - balance
        if diff != 0:
            user_rows.append(Ledger.row(uid, diff, 'migration_reconcile', ts=migration_ts, source='backfill',
                                        note=f"Replayed history gave {balance}, users.json had {user['points']} at migration"))
            report['reconciled'].append((user['name'], uid, user['points'], balance, diff))
        rows += user_rows
    return rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = os.path.dirname(os.path.abspath(__file__))
    parser.add_argument('--data-dir', default=here, help='folder with users.json, games.json, transactions.csv')
    parser.add_argument('--db', default=None, help='ledger database to create (default: DATA_DIR/inhouse.db)')
    parser.add_argument('--write', action='store_true', help='actually write the database (default: dry run)')
    args = parser.parse_args()

    data_dir = os.path.abspath(args.data_dir)
    db_path = args.db or os.path.join(data_dir, 'inhouse.db')

    if args.write and os.path.exists(db_path):
        existing = Ledger(db_path)
        count = existing.count()
        existing.close()
        if count:
            sys.exit(f"Refusing to migrate: {db_path} already has {count} ledger rows.")

    users = userTable(os.path.join(data_dir, 'users.json'))
    games = gameManager(os.path.join(data_dir, 'games.json'), users=users)
    transactions = loadTransactions(os.path.join(data_dir, 'transactions.csv'))

    migration_ts = now()
    rows, report = buildRows(users, games, transactions, migration_ts)

    ledger = Ledger(db_path if args.write else ':memory:')
    ledger.append_many(rows)

    # Verify: every user's ledger sum equals users.json
    balances = ledger.balances()
    mismatches = [(u['name'], u['points'], balances.get(u['id'], 0)) for u in users.user_list
                  if balances.get(u['id'], 0) != u['points']]

    print(f"{'WRITE' if args.write else 'DRY RUN'}: {db_path if args.write else '(in memory)'}")
    print(f"Data: {len(users.user_list)} users, {len(games.getAllGames())} games, {len(transactions)} transactions")
    print(f"Ledger rows: {ledger.count()}")
    for reason, n in sorted(Counter(r['reason'] for r in rows).items()):
        print(f"  {reason:<20} {n:>6}")
    print(f"Users needing a migration_reconcile row: {len(report['reconciled'])} "
          f"(net {sum(r[4] for r in report['reconciled'])}, abs {sum(abs(r[4]) for r in report['reconciled'])})")
    for name, uid, points, replayed, diff in sorted(report['reconciled'], key=lambda r: -abs(r[4])):
        print(f"  {name[:24]:<24} {uid:>20}  users.json {points:>7}  replayed {replayed:>7}  reconcile {diff:>+7}")
    if report['unknown_tx_users']:
        print(f"Transactions mention ids not in users.json: {sorted(report['unknown_tx_users'])}")
    print(f"Check ledger sum == users.json points: {'OK' if not mismatches else f'{len(mismatches)} MISMATCHES'}")
    for m in mismatches:
        print(f"  {m}")
    ledger.close()
    if mismatches:
        sys.exit(1)


if __name__ == '__main__':
    main()
