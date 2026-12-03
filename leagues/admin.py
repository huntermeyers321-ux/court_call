from django.contrib import admin

from .models import League, Match, Player, Session, Team


@admin.register(League)
class LeagueAdmin(admin.ModelAdmin):
    list_display = ("name", "level", "division", "join_code", "spectator_code", "is_active")


admin.site.register(Player)
admin.site.register(Team)
admin.site.register(Session)
admin.site.register(Match)
