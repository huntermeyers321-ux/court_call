"""
Data model for the pickleball league manager.

League  -> the thing Rachel creates (level + division + codes)
Player  -> a name Rachel types in (players do not get accounts)
Team    -> a fixed pair of players (team divisions only; scrambles rotate partners)
Session -> one league night / one day of play, with its own games-per-team
Match   -> one game: two sides, a court, a time slot (round), and a score
"""
from django.conf import settings
from django.db import models

from .services.codes import generate_code


class League(models.Model):
    LEVEL_CHOICES = [
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
    ]
    DIVISION_CHOICES = [
        ("womens", "Women's"),
        ("mens", "Men's"),
        ("mixed", "Mixed"),
        ("scramble", "Scramble"),
    ]

    name = models.CharField(max_length=100)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES)
    division = models.CharField(max_length=20, choices=DIVISION_CHOICES)
    courts = models.PositiveSmallIntegerField(
        default=3, help_text="How many courts this league may use at one time."
    )
    points_to_win = models.PositiveSmallIntegerField(default=11)
    notes = models.TextField(blank=True)

    # Codes are generated automatically and never use 0/O or 1/I/L.
    join_code = models.CharField(max_length=8, unique=True, editable=False)
    spectator_code = models.CharField(max_length=8, unique=True, editable=False)

    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.get_level_display()} {self.get_division_display()})"

    @property
    def is_scramble(self):
        return self.division == "scramble"

    @property
    def entrant_label(self):
        """What a 'competitor' is called in this league."""
        return "Player" if self.is_scramble else "Team"

    def save(self, *args, **kwargs):
        if not self.join_code:
            self.join_code = generate_code(League, "join_code", "spectator_code")
        if not self.spectator_code:
            self.spectator_code = generate_code(League, "join_code", "spectator_code")
        super().save(*args, **kwargs)

    def regenerate_codes(self):
        self.join_code = generate_code(League, "join_code", "spectator_code")
        self.spectator_code = generate_code(League, "join_code", "spectator_code")
        self.save()


class Player(models.Model):
    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="players")
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["name"]
        unique_together = [("league", "name")]

    def __str__(self):
        return self.name


class Team(models.Model):
    """A fixed pair in a Women's / Men's / Mixed league."""

    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=120)
    players = models.ManyToManyField(Player, related_name="teams", blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Session(models.Model):
    """One night (or one day) of league play."""

    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="sessions")
    number = models.PositiveSmallIntegerField()
    date = models.DateField()
    games_per_team = models.PositiveSmallIntegerField(
        default=6, help_text="Games each team (or each player in a scramble) plays this session."
    )
    scores_locked = models.BooleanField(
        default=False, help_text="When locked, players can no longer enter or change scores."
    )

    class Meta:
        ordering = ["number"]
        unique_together = [("league", "number")]

    def __str__(self):
        return f"Week {self.number} - {self.date:%b %d}"

    @property
    def has_schedule(self):
        return self.matches.exists()

    @property
    def rounds(self):
        """Matches grouped by time slot, for the schedule page."""
        grouped = {}
        for m in self.matches.select_related("team_a", "team_b").prefetch_related(
            "side_a_players", "side_b_players"
        ):
            grouped.setdefault(m.round_number, []).append(m)
        return sorted(grouped.items())

    @property
    def court_count(self):
        """Columns for the court grid: the league's courts, or more if a schedule used more."""
        used = max((m.court for m in self.matches.all()), default=0)
        return max(self.league.courts, used)

    @property
    def court_numbers(self):
        return range(1, self.court_count + 1)

    @property
    def grid(self):
        """Rows of (round_number, [match-or-None per court]) for the compact court grid."""
        n = self.court_count
        rows = []
        for round_number, matches in self.rounds:
            cells = [None] * n
            for m in matches:
                if 1 <= m.court <= n:
                    cells[m.court - 1] = m
            rows.append((round_number, cells))
        return rows

    @property
    def is_complete(self):
        return self.has_schedule and not self.matches.filter(score_a__isnull=True).exists()


class Match(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="matches")
    round_number = models.PositiveSmallIntegerField(help_text="Time slot within the session.")
    court = models.PositiveSmallIntegerField()

    # Team divisions fill team_a / team_b. Scrambles fill only the player lists.
    team_a = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    team_b = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    side_a_players = models.ManyToManyField(Player, related_name="matches_as_a", blank=True)
    side_b_players = models.ManyToManyField(Player, related_name="matches_as_b", blank=True)

    score_a = models.PositiveSmallIntegerField(null=True, blank=True)
    score_b = models.PositiveSmallIntegerField(null=True, blank=True)
    score_entered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["session", "round_number", "court"]

    def __str__(self):
        return f"{self.side_a_label} vs {self.side_b_label}"

    @property
    def is_scored(self):
        return self.score_a is not None and self.score_b is not None

    @property
    def side_a_label(self):
        if self.team_a_id:
            return self.team_a.name
        return " & ".join(p.name for p in self.side_a_players.all())

    @property
    def side_b_label(self):
        if self.team_b_id:
            return self.team_b.name
        return " & ".join(p.name for p in self.side_b_players.all())

    @property
    def winner(self):
        """'a', 'b', or None (unscored / tie)."""
        if not self.is_scored or self.score_a == self.score_b:
            return None
        return "a" if self.score_a > self.score_b else "b"
