"""
Load realistic demo data so the app is never empty when Rachel opens it.

    python manage.py seed_demo          # adds the demo leagues if they don't exist
    python manage.py seed_demo --reset  # deletes them first and rebuilds
"""
import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from leagues.models import League, Player, Session, Team
from leagues.services.scheduling import generate_session_schedule, record_score

WOMEN = [
    ("Rachel C.", "Dana W."), ("Kim P.", "Lisa M."), ("Tara B.", "Molly S."), ("Jen R.", "Ava T."),
    ("Nicole H.", "Beth L."), ("Sara K.", "Amy D."), ("Erin F.", "Claire N."), ("Holly G.", "Megan O."),
]
MIXED = [
    ("Josh A.", "Kate M."), ("Johnny B.", "Rachel C."), ("Ian S.", "Maya R."), ("Chris D.", "Elle V."),
    ("Nate P.", "Zoe W."), ("Hunter M.", "Grace T."),
]
SCRAMBLE = ["Mark T.", "Paul R.", "Greg S.", "Tom H.", "Dave L.", "Steve K.", "Ron M.", "Bill C.", "Jeff N.", "Gary W.", "Ken B.", "Luis O."]


def next_weekday(weekday):
    today = date.today()
    days = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=days)


class Command(BaseCommand):
    help = "Create demo leagues with schedules and scores."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo leagues first.")

    def handle(self, *args, **options):
        names = ["Monday Night Women's", "Thursday Mixed Doubles", "Saturday Scramble"]
        if options["reset"]:
            League.objects.filter(name__in=names).delete()
        if League.objects.filter(name__in=names).exists():
            self.stdout.write("Demo leagues already exist. Use --reset to rebuild.")
            return

        rng = random.Random(7)

        def score_session(session, fraction=1.0):
            matches = list(session.matches.all())
            for m in matches[: int(len(matches) * fraction)]:
                winner_a = rng.random() < 0.5
                lose = rng.randint(2, 10)
                record_score(m, 11 if winner_a else lose, lose if winner_a else 11)

        # 1) Four-week women's league: 8 teams, 3 courts, play each other twice over the league
        league = League.objects.create(
            name=names[0], level="intermediate", division="womens", courts=3,
            notes="Mondays 6-9pm. Same teams all four weeks.",
        )
        for a, b in WOMEN:
            team = Team.objects.create(league=league, name=f"{a.split()[0]} / {b.split()[0]}")
            team.players.set([Player.objects.create(league=league, name=a), Player.objects.create(league=league, name=b)])
        start = next_weekday(0) - timedelta(weeks=2)
        for n, games in enumerate([6, 8, 6, 8], start=1):
            s = Session.objects.create(league=league, number=n, date=start + timedelta(weeks=n - 1), games_per_team=games)
            generate_session_schedule(s)
            if n == 1:
                score_session(s)
                s.scores_locked = True
                s.save()
            elif n == 2:
                score_session(s, 0.6)

        # 2) One-day mixed event: 6 teams, 2 courts, everyone plays everyone once
        league = League.objects.create(name=names[1], level="beginner", division="mixed", courts=2)
        for a, b in MIXED:
            team = Team.objects.create(league=league, name=f"{a.split()[0]} & {b.split()[0]}")
            team.players.set([Player.objects.create(league=league, name=a), Player.objects.create(league=league, name=b)])
        s = Session.objects.create(league=league, number=1, date=next_weekday(3), games_per_team=5)
        generate_session_schedule(s)

        # 3) Scramble: 12 individuals rotating partners on 3 courts
        league = League.objects.create(name=names[2], level="advanced", division="scramble", courts=3)
        for n in SCRAMBLE:
            Player.objects.create(league=league, name=n)
        s = Session.objects.create(league=league, number=1, date=next_weekday(5), games_per_team=4)
        generate_session_schedule(s)
        score_session(s, 0.5)

        # Fixed, memorable codes for the demo leagues so they survive every redeploy
        # (letters only from the code alphabet: no 0/O/1/I/L).
        fixed = {names[0]: ("MNW222", "MNW333"), names[1]: ("TMD222", "TMD333"), names[2]: ("SAT222", "SAT333")}
        for l in League.objects.filter(name__in=names):
            l.join_code, l.spectator_code = fixed[l.name]
            l.save(update_fields=["join_code", "spectator_code"])
            self.stdout.write(f"{l.name}: join {l.join_code}  spectator {l.spectator_code}")
        self.stdout.write(self.style.SUCCESS("Demo data loaded."))
