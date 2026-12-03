"""
Standings, the way Rachel ranks: wins and losses first, then total points
scored, then point differential (points for minus points against).
Team leagues rank teams; scrambles rank individual players.
"""
from dataclasses import dataclass


@dataclass
class Row:
    entrant: object
    name: str
    played: int = 0
    wins: int = 0
    losses: int = 0
    points_for: int = 0
    points_against: int = 0
    rank: int = 0

    @property
    def diff(self):
        return self.points_for - self.points_against

    @property
    def record(self):
        return f"{self.wins}-{self.losses}"


def _apply(row, scored, allowed):
    row.played += 1
    row.points_for += scored
    row.points_against += allowed
    if scored > allowed:
        row.wins += 1
    elif scored < allowed:
        row.losses += 1


def league_standings(league, session=None):
    """Return ranked Row objects for a league (or a single session of it)."""
    from leagues.models import Match

    matches = Match.objects.filter(session__league=league, score_a__isnull=False, score_b__isnull=False)
    if session is not None:
        matches = matches.filter(session=session)
    matches = matches.select_related("team_a", "team_b").prefetch_related("side_a_players", "side_b_players")

    rows = {}
    if league.is_scramble:
        for p in league.players.all():
            rows[p.id] = Row(entrant=p, name=p.name)
        for m in matches:
            for p in m.side_a_players.all():
                _apply(rows.setdefault(p.id, Row(entrant=p, name=p.name)), m.score_a, m.score_b)
            for p in m.side_b_players.all():
                _apply(rows.setdefault(p.id, Row(entrant=p, name=p.name)), m.score_b, m.score_a)
    else:
        for t in league.teams.all():
            rows[t.id] = Row(entrant=t, name=t.name)
        for m in matches:
            if m.team_a_id:
                _apply(rows.setdefault(m.team_a_id, Row(entrant=m.team_a, name=m.team_a.name)), m.score_a, m.score_b)
            if m.team_b_id:
                _apply(rows.setdefault(m.team_b_id, Row(entrant=m.team_b, name=m.team_b.name)), m.score_b, m.score_a)

    ranked = sorted(rows.values(), key=lambda r: (-r.wins, r.losses, -r.points_for, -r.diff, r.name.lower()))
    for i, r in enumerate(ranked, start=1):
        r.rank = i
    return ranked
