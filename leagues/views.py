from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    AdminCreateForm,
    CodeForm,
    LeagueCreateForm,
    LeagueForm,
    PlayersAddForm,
    ScoreForm,
    SessionForm,
    TeamForm,
)
from .models import League, Match, Player, Session, Team
from .services.codes import normalize_code
from .services.scheduling import generate_session_schedule, record_score
from .services.standings import league_standings


# --------------------------------------------------------------------------- #
# Public: players and spectators (no account needed)
# --------------------------------------------------------------------------- #
def league_from_code(code):
    """Return (league, role) for a join or spectator code, or raise 404."""
    code = normalize_code(code)
    league = League.objects.filter(join_code=code, is_active=True).first()
    if league:
        return league, "player"
    league = League.objects.filter(spectator_code=code, is_active=True).first()
    if league:
        return league, "spectator"
    raise Http404


def home(request):
    open_leagues = League.objects.filter(is_active=True).order_by("id")[:6]
    return render(request, "leagues/home.html", {"form": CodeForm(), "open_leagues": open_leagues})


def enter_code(request):
    form = CodeForm(request.POST or None)
    if form.is_valid():
        try:
            league, _role = league_from_code(form.cleaned_data["code"])
        except Http404:
            form.add_error("code", "No league found with that code. Check it and try again.")
        else:
            return redirect("leagues:play", code=normalize_code(form.cleaned_data["code"]))
    return render(request, "leagues/home.html", {"form": form})


def current_session(sessions):
    """The week players most likely want: the first one still being played, else the last one."""
    for s in sessions:
        if not s.is_complete:
            return s
    return sessions[-1] if sessions else None


def play(request, code):
    league, role = league_from_code(code)
    sessions = list(league.sessions.all())
    week = request.GET.get("week")
    if week == "all":
        focus = None
    elif week:
        focus = next((s for s in sessions if str(s.id) == week), None)
        if focus is None:
            focus = current_session(sessions)
    else:
        focus = current_session(sessions)
    return render(
        request,
        "leagues/play.html",
        {
            "league": league,
            "role": role,
            "code": normalize_code(code),
            "sessions": sessions,
            "standings": league_standings(league),
            "focus": focus,
            "score_form": ScoreForm(),
            "can_score": role == "player",
        },
    )


@require_POST
def enter_score(request, code, match_id):
    league, role = league_from_code(code)
    if role != "player":
        raise Http404
    match = get_object_or_404(Match, id=match_id, session__league=league)
    if match.session.scores_locked:
        messages.error(request, "Scores for that week are locked. Ask the league admin to change it.")
    else:
        form = ScoreForm(request.POST)
        if form.is_valid():
            record_score(match, form.cleaned_data["score_a"], form.cleaned_data["score_b"])
            messages.success(request, f"Saved: {match.side_a_label} {match.score_a} - {match.score_b} {match.side_b_label}")
        else:
            messages.error(request, "Enter both scores as whole numbers.")
    return redirect(f"{redirect('leagues:play', code=code).url}?week={match.session_id}#match-{match.id}")


# --------------------------------------------------------------------------- #
# Admin side (Rachel and her co-admins; Django staff users)
# --------------------------------------------------------------------------- #
@staff_member_required
def dashboard(request):
    leagues = League.objects.annotate(n_players=Count("players", distinct=True), n_sessions=Count("sessions", distinct=True))
    return render(request, "leagues/dashboard.html", {"leagues": leagues})


@staff_member_required
def league_create(request):
    form = LeagueCreateForm(request.POST or None)
    if form.is_valid():
        league = form.save(commit=False)
        league.created_by = request.user
        league.save()
        first = form.cleaned_data["first_date"]
        for n in range(form.cleaned_data["weeks"]):
            Session.objects.create(
                league=league, number=n + 1, date=first + timedelta(weeks=n),
                games_per_team=form.cleaned_data["games_per_team"],
            )
        messages.success(request, f"League created. Join code {league.join_code}, spectator code {league.spectator_code}.")
        return redirect("leagues:league_detail", league_id=league.id)
    return render(request, "leagues/league_form.html", {"form": form, "title": "New league"})


@staff_member_required
def league_edit(request, league_id):
    league = get_object_or_404(League, id=league_id)
    form = LeagueForm(request.POST or None, instance=league)
    if form.is_valid():
        form.save()
        messages.success(request, "League updated.")
        return redirect("leagues:league_detail", league_id=league.id)
    return render(request, "leagues/league_form.html", {"form": form, "title": f"Edit {league.name}", "league": league})


@staff_member_required
def league_detail(request, league_id):
    league = get_object_or_404(League, id=league_id)
    free_players = league.players.filter(teams__isnull=True)
    return render(
        request,
        "leagues/league_detail.html",
        {
            "league": league,
            "players_form": PlayersAddForm(),
            "team_form": None if league.is_scramble else TeamForm(league),
            "session_form": SessionForm(initial={"games_per_team": 6}),
            "sessions": league.sessions.all(),
            "teams": league.teams.prefetch_related("players"),
            "free_players": free_players,
            "standings": league_standings(league),
            "score_form": ScoreForm(),
            "can_score": True,
            "role": "admin",
        },
    )


@staff_member_required
@require_POST
def league_toggle_active(request, league_id):
    league = get_object_or_404(League, id=league_id)
    league.is_active = not league.is_active
    league.save()
    messages.success(request, f"League is now {'open' if league.is_active else 'closed'} to players.")
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
@require_POST
def league_regenerate_codes(request, league_id):
    league = get_object_or_404(League, id=league_id)
    league.regenerate_codes()
    messages.success(request, "New codes generated. Share the new join code with players.")
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
@require_POST
def league_delete(request, league_id):
    league = get_object_or_404(League, id=league_id)
    league.delete()
    messages.success(request, "League deleted.")
    return redirect("leagues:dashboard")


# ---- players and teams ---------------------------------------------------- #
@staff_member_required
@require_POST
def players_add(request, league_id):
    league = get_object_or_404(League, id=league_id)
    form = PlayersAddForm(request.POST)
    if form.is_valid():
        added = 0
        for name in form.cleaned_names():
            _, created = Player.objects.get_or_create(league=league, name=name)
            added += created
        messages.success(request, f"Added {added} player{'s' if added != 1 else ''}.")
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
@require_POST
def player_delete(request, player_id):
    player = get_object_or_404(Player, id=player_id)
    league_id = player.league_id
    player.delete()
    return redirect("leagues:league_detail", league_id=league_id)


@staff_member_required
@require_POST
def team_create(request, league_id):
    league = get_object_or_404(League, id=league_id)
    form = TeamForm(league, request.POST)
    if form.is_valid():
        p1, p2 = form.cleaned_data["player1"], form.cleaned_data["player2"]
        name = form.cleaned_data["name"] or f"{p1.name} / {p2.name}"
        team = Team.objects.create(league=league, name=name)
        team.players.set([p1, p2])
        messages.success(request, f"Team {team.name} created.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
@require_POST
def teams_auto(request, league_id):
    """Pair up the players who are not on a team yet, in the order they were entered."""
    league = get_object_or_404(League, id=league_id)
    free = list(league.players.filter(teams__isnull=True).order_by("id"))
    made = 0
    for i in range(0, len(free) - 1, 2):
        p1, p2 = free[i], free[i + 1]
        team = Team.objects.create(league=league, name=f"{p1.name} / {p2.name}")
        team.players.set([p1, p2])
        made += 1
    messages.success(request, f"Created {made} team{'s' if made != 1 else ''}.")
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
@require_POST
def team_delete(request, team_id):
    team = get_object_or_404(Team, id=team_id)
    league_id = team.league_id
    team.delete()
    return redirect("leagues:league_detail", league_id=league_id)


# ---- sessions (weeks) ----------------------------------------------------- #
@staff_member_required
@require_POST
def session_add(request, league_id):
    league = get_object_or_404(League, id=league_id)
    form = SessionForm(request.POST)
    if form.is_valid():
        session = form.save(commit=False)
        session.league = league
        last = league.sessions.order_by("-number").first()
        session.number = (last.number + 1) if last else 1
        session.save()
        messages.success(request, f"Week {session.number} added.")
    return redirect("leagues:league_detail", league_id=league.id)


@staff_member_required
def session_edit(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    form = SessionForm(request.POST or None, instance=session)
    if form.is_valid():
        form.save()
        messages.success(request, "Week updated. Regenerate the schedule if you changed the number of games.")
        return redirect("leagues:league_detail", league_id=session.league_id)
    return render(request, "leagues/session_form.html", {"form": form, "session": session})


@staff_member_required
@require_POST
def session_generate(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    league = session.league
    count = league.players.count() if league.is_scramble else league.teams.count()
    minimum = 4 if league.is_scramble else 2
    if count < minimum:
        messages.error(request, f"Add at least {minimum} {league.entrant_label.lower()}s before generating a schedule.")
    else:
        created = generate_session_schedule(session)
        messages.success(request, f"Schedule built: {created} games for week {session.number}.")
    return redirect(f"{redirect('leagues:league_detail', league_id=league.id).url}#week-{session.id}")


@staff_member_required
@require_POST
def session_toggle_lock(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    session.scores_locked = not session.scores_locked
    session.save()
    messages.success(request, f"Week {session.number} scores {'locked' if session.scores_locked else 'unlocked'}.")
    return redirect(f"{redirect('leagues:league_detail', league_id=session.league_id).url}#week-{session.id}")


@staff_member_required
@require_POST
def session_delete(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    league_id = session.league_id
    session.delete()
    return redirect("leagues:league_detail", league_id=league_id)


@staff_member_required
@require_POST
def admin_score(request, match_id):
    """Admins can enter or fix a score even when the week is locked."""
    match = get_object_or_404(Match, id=match_id)
    form = ScoreForm(request.POST)
    if form.is_valid():
        record_score(match, form.cleaned_data["score_a"], form.cleaned_data["score_b"])
        messages.success(request, f"Saved: {match.side_a_label} {match.score_a} - {match.score_b} {match.side_b_label}")
    else:
        messages.error(request, "Enter both scores as whole numbers.")
    return redirect(f"{redirect('leagues:league_detail', league_id=match.session.league_id).url}#match-{match.id}")


# ---- co-administrators ---------------------------------------------------- #
@staff_member_required
def admins(request):
    form = AdminCreateForm(request.POST or None)
    if form.is_valid():
        user = form.save()
        messages.success(request, f"Admin account '{user.username}' created.")
        return redirect("leagues:admins")
    return render(request, "leagues/admins.html", {"form": form, "admins": User.objects.filter(is_staff=True).order_by("username")})


@staff_member_required
@require_POST
def admin_delete(request, user_id):
    user = get_object_or_404(User, id=user_id, is_staff=True)
    if user == request.user:
        messages.error(request, "You can't remove your own account.")
    elif user.is_superuser:
        messages.error(request, "The owner account can't be removed.")
    else:
        user.delete()
        messages.success(request, "Admin removed.")
    return redirect("leagues:admins")
