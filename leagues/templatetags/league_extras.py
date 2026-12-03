from django import template

register = template.Library()


@register.filter
def side_class(match, side):
    """CSS class for a side of a match: winner / loser / nothing yet."""
    if not match.is_scored:
        return ""
    if match.winner == side:
        return "side-win"
    if match.winner is None:
        return ""
    return "side-loss"


DIVISION_ICONS = {
    "womens": ("bi-gender-female", "div-womens"),
    "mens": ("bi-gender-male", "div-mens"),
    "mixed": ("bi-gender-ambiguous", "div-mixed"),
    "scramble": ("bi-shuffle", "div-scramble"),
}


@register.simple_tag
def division_icon(league, extra=""):
    """Small icon for a league's division: women's, men's, mixed or scramble."""
    from django.utils.html import format_html

    icon, cls = DIVISION_ICONS.get(league.division, ("bi-circle", ""))
    return format_html(
        '<i class="bi {} div-icon {} {}" title="{}" aria-label="{}"></i>',
        icon, cls, extra, league.get_division_display(), league.get_division_display(),
    )
