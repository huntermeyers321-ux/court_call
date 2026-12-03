from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import League, Player, Session, Team


class LeagueForm(forms.ModelForm):
    class Meta:
        model = League
        fields = ["name", "level", "division", "courts", "points_to_win", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}


class LeagueCreateForm(LeagueForm):
    """Create a league and its weeks in one go."""

    weeks = forms.IntegerField(min_value=1, max_value=16, initial=1, label="Number of weeks (1 = one-day event)")
    first_date = forms.DateField(label="First play date", widget=forms.DateInput(attrs={"type": "date"}))
    games_per_team = forms.IntegerField(min_value=1, max_value=30, initial=6, label="Games per team each week")


class PlayersAddForm(forms.Form):
    names = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "One player per line"}),
        label="Player names",
    )

    def cleaned_names(self):
        seen, out = set(), []
        for line in self.cleaned_data["names"].splitlines():
            name = " ".join(line.split())
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append(name)
        return out


class TeamForm(forms.Form):
    name = forms.CharField(max_length=120, required=False, label="Team name (optional)")
    player1 = forms.ModelChoiceField(queryset=Player.objects.none())
    player2 = forms.ModelChoiceField(queryset=Player.objects.none())

    def __init__(self, league, *args, **kwargs):
        super().__init__(*args, **kwargs)
        free = league.players.filter(teams__isnull=True)
        self.fields["player1"].queryset = free
        self.fields["player2"].queryset = free

    def clean(self):
        data = super().clean()
        if data.get("player1") and data.get("player1") == data.get("player2"):
            raise forms.ValidationError("Pick two different players.")
        return data


class SessionForm(forms.ModelForm):
    class Meta:
        model = Session
        fields = ["date", "games_per_team"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}


class ScoreForm(forms.Form):
    score_a = forms.IntegerField(min_value=0, max_value=99)
    score_b = forms.IntegerField(min_value=0, max_value=99)


class CodeForm(forms.Form):
    code = forms.CharField(max_length=12, label="Join or spectator code")


class AdminCreateForm(UserCreationForm):
    """Co-administrators get exactly the same rights as Rachel."""

    class Meta:
        model = User
        fields = ["username", "first_name"]

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = True
        if commit:
            user.save()
        return user
