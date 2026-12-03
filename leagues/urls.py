from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "leagues"

urlpatterns = [
    # public
    path("", views.home, name="home"),
    path("enter/", views.enter_code, name="enter_code"),
    path("play/<str:code>/", views.play, name="play"),
    path("play/<str:code>/match/<int:match_id>/score/", views.enter_score, name="enter_score"),
    # auth
    path("login/", auth_views.LoginView.as_view(template_name="leagues/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # admin
    path("manage/", views.dashboard, name="dashboard"),
    path("manage/admins/", views.admins, name="admins"),
    path("manage/admins/<int:user_id>/delete/", views.admin_delete, name="admin_delete"),
    path("manage/leagues/new/", views.league_create, name="league_create"),
    path("manage/leagues/<int:league_id>/", views.league_detail, name="league_detail"),
    path("manage/leagues/<int:league_id>/edit/", views.league_edit, name="league_edit"),
    path("manage/leagues/<int:league_id>/toggle/", views.league_toggle_active, name="league_toggle_active"),
    path("manage/leagues/<int:league_id>/codes/", views.league_regenerate_codes, name="league_regenerate_codes"),
    path("manage/leagues/<int:league_id>/delete/", views.league_delete, name="league_delete"),
    path("manage/leagues/<int:league_id>/players/add/", views.players_add, name="players_add"),
    path("manage/players/<int:player_id>/delete/", views.player_delete, name="player_delete"),
    path("manage/leagues/<int:league_id>/teams/add/", views.team_create, name="team_create"),
    path("manage/leagues/<int:league_id>/teams/auto/", views.teams_auto, name="teams_auto"),
    path("manage/teams/<int:team_id>/delete/", views.team_delete, name="team_delete"),
    path("manage/leagues/<int:league_id>/weeks/add/", views.session_add, name="session_add"),
    path("manage/weeks/<int:session_id>/edit/", views.session_edit, name="session_edit"),
    path("manage/weeks/<int:session_id>/generate/", views.session_generate, name="session_generate"),
    path("manage/weeks/<int:session_id>/lock/", views.session_toggle_lock, name="session_toggle_lock"),
    path("manage/weeks/<int:session_id>/delete/", views.session_delete, name="session_delete"),
    path("manage/matches/<int:match_id>/score/", views.admin_score, name="admin_score"),
]
