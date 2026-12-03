"""
Schedule generation.

Two cases, both driven by the three things Rachel asked for: how many
entrants, how many games each, and how many courts she will allow.

Team leagues (Women's / Men's / Mixed): a round robin where every team plays
every other team. If games_per_team is bigger than (teams - 1), the round
robin simply repeats so teams play each other twice (or more).

Scrambles: individuals rotate partners. Each game needs four players, so we
build games greedily, preferring partners and opponents a player has not
had yet.
"""
import random
from itertools import combinations

from django.db import transaction
from django.utils import timezone


# --------------------------------------------------------------------------- #
# Round robin for teams
# --------------------------------------------------------------------------- #
def round_robin_rounds(items):
    """
    Classic 'circle method'. Returns a list of rounds; each round is a list of
    (a, b) pairings where nobody appears twice. With an odd count one entrant
    sits out each round (paired with None).
    """
    items = list(items)
    if len(items) % 2 == 1:
        items.append(None)
    n = len(items)
    rounds = []
    for _ in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = items[i], items[n - 1 - i]
            if a is not None and b is not None:
                pairs.append((a, b))
        rounds.append(pairs)
        # rotate everyone except the first entrant
        items = [items[0]] + [items[-1]] + items[1:-1]
    return rounds


def team_matchups(teams, games_per_team):
    """
    Ordered list of (team_a, team_b) pairings so every team ends up with
    games_per_team games. Cycles the round robin as many times as needed.
    """
    teams = list(teams)
    if len(teams) < 2:
        return []
    games = {t: 0 for t in teams}
    matchups = []
    cycles = 0
    while min(games.values()) < games_per_team and cycles < games_per_team + 1:
        for rnd in round_robin_rounds(teams):
            for a, b in rnd:
                if games[a] < games_per_team and games[b] < games_per_team:
                    matchups.append((a, b))
                    games[a] += 1
                    games[b] += 1
        cycles += 1
    return matchups


def pack_into_slots(matchups, courts, busy_key=lambda side: [side]):
    """
    Put matchups into time slots. A slot holds at most `courts` games and no
    entrant may appear twice in the same slot. Games go into the earliest slot
    that fits them, so the schedule keeps the round-robin flavour.
    Returns a list of slots; each slot is a list of (court_number, a, b).
    """
    slots = []  # each: {"games": [...], "busy": set()}
    for a, b in matchups:
        entrants = set(busy_key(a)) | set(busy_key(b))
        placed = False
        for slot in slots:
            if len(slot["games"]) < courts and not (slot["busy"] & entrants):
                slot["games"].append((len(slot["games"]) + 1, a, b))
                slot["busy"] |= entrants
                placed = True
                break
        if not placed:
            slots.append({"games": [(1, a, b)], "busy": set(entrants)})
    return [s["games"] for s in slots]


# --------------------------------------------------------------------------- #
# Scramble (rotating partners)
# --------------------------------------------------------------------------- #
def scramble_games(players, games_per_player, courts, seed=None):
    """
    Build scramble time slots. Each slot has up to `courts` games of 4 players.
    Players with the fewest games so far get priority, partners are chosen to
    avoid repeats, and opponents likewise.
    Returns a list of slots; each slot is a list of (court, (p1, p2), (p3, p4)).
    """
    rng = random.Random(seed)
    players = list(players)
    if len(players) < 4:
        return []
    games = {p: 0 for p in players}
    partnered = {p: {} for p in players}  # partnered[p][q] = times p and q were partners
    opposed = {p: {} for p in players}

    def partner_score(p, q):
        return partnered[p].get(q, 0)

    def opp_score(pair1, pair2):
        return sum(opposed[p].get(q, 0) for p in pair1 for q in pair2)

    slots = []
    safety = 0
    while min(games.values()) < games_per_player and safety < 200:
        safety += 1
        # who needs games the most plays first; shuffle to break ties fairly
        pool = [p for p in players if games[p] < games_per_player]
        rng.shuffle(pool)
        pool.sort(key=lambda p: games[p])
        # top up with players who are already done so games can be filled
        if len(pool) % 4:
            extras = [p for p in players if p not in pool]
            rng.shuffle(extras)
            pool += extras[: (4 - len(pool) % 4) % 4]
        pool = pool[: courts * 4]
        pool = pool[: len(pool) - len(pool) % 4]
        if len(pool) < 4:
            break

        # pair into partners, greedily avoiding repeats
        remaining = list(pool)
        pairs = []
        while remaining:
            p = remaining.pop(0)
            q = min(remaining, key=lambda x: (partner_score(p, x), rng.random()))
            remaining.remove(q)
            pairs.append((p, q))

        # pair the pairs into games, greedily avoiding repeat opponents
        slot = []
        court = 1
        while len(pairs) >= 2:
            pair1 = pairs.pop(0)
            pair2 = min(pairs, key=lambda x: (opp_score(pair1, x), rng.random()))
            pairs.remove(pair2)
            slot.append((court, pair1, pair2))
            court += 1
            for a, b in (pair1, pair2):
                partnered[a][b] = partnered[a].get(b, 0) + 1
                partnered[b][a] = partnered[b].get(a, 0) + 1
            for a in pair1:
                for b in pair2:
                    opposed[a][b] = opposed[a].get(b, 0) + 1
                    opposed[b][a] = opposed[b].get(a, 0) + 1
            for p in pair1 + pair2:
                games[p] += 1
        if slot:
            slots.append(slot)
    return slots


# --------------------------------------------------------------------------- #
# Writing a session's schedule to the database
# --------------------------------------------------------------------------- #
@transaction.atomic
def generate_session_schedule(session):
    """Delete any existing matches for the session and build a fresh schedule."""
    from leagues.models import Match  # local import avoids a circular import

    league = session.league
    session.matches.all().delete()
    created = 0

    if league.is_scramble:
        players = list(league.players.all())
        slots = scramble_games(players, session.games_per_team, league.courts, seed=session.id)
        for round_number, slot in enumerate(slots, start=1):
            for court, pair1, pair2 in slot:
                m = Match.objects.create(session=session, round_number=round_number, court=court)
                m.side_a_players.set(pair1)
                m.side_b_players.set(pair2)
                created += 1
    else:
        teams = list(league.teams.prefetch_related("players"))
        matchups = team_matchups(teams, session.games_per_team)
        slots = pack_into_slots(matchups, league.courts)
        for round_number, slot in enumerate(slots, start=1):
            for court, a, b in slot:
                m = Match.objects.create(
                    session=session, round_number=round_number, court=court, team_a=a, team_b=b
                )
                m.side_a_players.set(a.players.all())
                m.side_b_players.set(b.players.all())
                created += 1
    return created


def record_score(match, score_a, score_b):
    match.score_a = score_a
    match.score_b = score_b
    match.score_entered_at = timezone.now()
    match.save()
