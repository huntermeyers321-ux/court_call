from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import League, Match, Player, Session, Team
from .services.codes import ALPHABET, normalize_code
from .services.scheduling import (
    generate_session_schedule,
    pack_into_slots,
    round_robin_rounds,
    scramble_games,
    team_matchups,
)
from .services.standings import league_standings


def make_team_league(n_teams=8, courts=3):
    league = League.objects.create(name="Monday Women's", level="beginner", division="womens", courts=courts)
    for i in range(n_teams):
        t = Team.objects.create(league=league, name=f"Team {i+1}")
        p1 = Player.objects.create(league=league, name=f"P{i+1}a")
        p2 = Player.objects.create(league=league, name=f"P{i+1}b")
        t.players.set([p1, p2])
    return league


class CodeTests(TestCase):
    def test_codes_avoid_confusing_characters(self):
        league = League.objects.create(name="x", level="beginner", division="mens")
        for ch in league.join_code + league.spectator_code:
            self.assertIn(ch, ALPHABET)
        self.assertNotEqual(league.join_code, league.spectator_code)

    def test_normalize_fixes_zero_and_case(self):
        self.assertEqual(normalize_code(" ab2d-e7 "), "AB2DE7")


class RoundRobinTests(TestCase):
    def test_everyone_plays_everyone_once(self):
        teams = list("ABCDEFGH")
        rounds = round_robin_rounds(teams)
        self.assertEqual(len(rounds), 7)
        seen = set()
        for rnd in rounds:
            used = []
            for a, b in rnd:
                seen.add(frozenset((a, b)))
                used += [a, b]
            self.assertEqual(len(used), len(set(used)))  # nobody twice in a round
        self.assertEqual(len(seen), 28)

    def test_odd_count_gets_byes(self):
        rounds = round_robin_rounds(list("ABCDE"))
        self.assertEqual(len(rounds), 5)
        self.assertTrue(all(len(r) == 2 for r in rounds))

    def test_play_each_other_twice(self):
        teams = list("ABCDEFGH")
        matchups = team_matchups(teams, 14)
        counts = {t: 0 for t in teams}
        for a, b in matchups:
            counts[a] += 1
            counts[b] += 1
        self.assertTrue(all(c == 14 for c in counts.values()))

    def test_slots_respect_courts(self):
        teams = list("ABCDEFGH")
        slots = pack_into_slots(team_matchups(teams, 7), courts=3)
        for slot in slots:
            self.assertLessEqual(len(slot), 3)
            busy = [x for _, a, b in slot for x in (a, b)]
            self.assertEqual(len(busy), len(set(busy)))
        self.assertEqual(sum(len(s) for s in slots), 28)


class ScrambleTests(TestCase):
    def test_everyone_gets_their_games(self):
        players = [f"p{i}" for i in range(9)]
        slots = scramble_games(players, games_per_player=4, courts=2, seed=1)
        games = {p: 0 for p in players}
        for slot in slots:
            self.assertLessEqual(len(slot), 2)
            busy = []
            for court, pair1, pair2 in slot:
                busy += list(pair1) + list(pair2)
                for p in pair1 + pair2:
                    games[p] += 1
            self.assertEqual(len(busy), len(set(busy)))
        self.assertTrue(all(g >= 4 for g in games.values()))


class ScheduleAndStandingsTests(TestCase):
    def test_generate_and_rank(self):
        league = make_team_league(4, courts=2)
        session = Session.objects.create(league=league, number=1, date=date(2027, 1, 4), games_per_team=3)
        created = generate_session_schedule(session)
        self.assertEqual(created, 6)
        for m in Match.objects.filter(session=session):
            m.score_a, m.score_b = (11, 5) if m.team_a.name == "Team 1" or m.team_b.name != "Team 1" else (5, 11)
            m.save()
        rows = league_standings(league)
        self.assertEqual(rows[0].name, "Team 1")
        self.assertEqual(rows[0].wins, 3)
        self.assertEqual(rows[0].rank, 1)

    def test_scramble_schedule_in_db(self):
        league = League.objects.create(name="Scramble", level="advanced", division="scramble", courts=2)
        for i in range(8):
            Player.objects.create(league=league, name=f"S{i}")
        session = Session.objects.create(league=league, number=1, date=date(2027, 1, 4), games_per_team=3)
        generate_session_schedule(session)
        self.assertGreater(session.matches.count(), 0)
        m = session.matches.first()
        self.assertEqual(m.side_a_players.count(), 2)
        self.assertEqual(m.side_b_players.count(), 2)


class ViewTests(TestCase):
    def setUp(self):
        self.league = make_team_league(4)
        self.session = Session.objects.create(league=self.league, number=1, date=date(2027, 1, 4), games_per_team=3)
        generate_session_schedule(self.session)
        self.admin = User.objects.create_user("rachel", password="pw12345!", is_staff=True)

    def test_join_code_lets_player_in_and_enter_score(self):
        r = self.client.post(reverse("leagues:enter_code"), {"code": self.league.join_code.lower()})
        self.assertEqual(r.status_code, 302)
        r = self.client.get(reverse("leagues:play", args=[self.league.join_code]))
        self.assertContains(r, "Team 1")
        match = self.session.matches.first()
        r = self.client.post(reverse("leagues:enter_score", args=[self.league.join_code, match.id]), {"score_a": 11, "score_b": 7})
        match.refresh_from_db()
        self.assertEqual((match.score_a, match.score_b), (11, 7))

    def test_locked_session_rejects_scores(self):
        self.session.scores_locked = True
        self.session.save()
        match = self.session.matches.first()
        self.client.post(reverse("leagues:enter_score", args=[self.league.join_code, match.id]), {"score_a": 11, "score_b": 7})
        match.refresh_from_db()
        self.assertIsNone(match.score_a)

    def test_spectator_is_read_only(self):
        match = self.session.matches.first()
        r = self.client.post(reverse("leagues:enter_score", args=[self.league.spectator_code, match.id]), {"score_a": 11, "score_b": 7})
        self.assertEqual(r.status_code, 404)
        r = self.client.get(reverse("leagues:play", args=[self.league.spectator_code]))
        self.assertContains(r, "Spectator")

    def test_bad_code(self):
        r = self.client.post(reverse("leagues:enter_code"), {"code": "ZZZZZZ"})
        self.assertContains(r, "No league found")

    def test_admin_pages_need_login(self):
        r = self.client.get(reverse("leagues:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.client.login(username="rachel", password="pw12345!")
        r = self.client.get(reverse("leagues:dashboard"))
        self.assertContains(r, "Monday Women")

    def test_admin_can_create_league_and_generate(self):
        self.client.login(username="rachel", password="pw12345!")
        r = self.client.post(reverse("leagues:league_create"), {
            "name": "Thursday Mixed", "level": "intermediate", "division": "mixed", "courts": 3, "points_to_win": 11, "notes": "",
            "weeks": 2, "first_date": "2027-02-04", "games_per_team": 6,
        })
        league = League.objects.get(name="Thursday Mixed")
        self.assertEqual(league.sessions.count(), 2)
        self.client.post(reverse("leagues:players_add", args=[league.id]), {"names": "Ann\nBea\nCat\nDee\nEve\nFay"})
        self.assertEqual(league.players.count(), 6)
        self.client.post(reverse("leagues:teams_auto", args=[league.id]))
        self.assertEqual(league.teams.count(), 3)
        s = league.sessions.first()
        self.client.post(reverse("leagues:session_generate", args=[s.id]))
        self.assertGreater(s.matches.count(), 0)
