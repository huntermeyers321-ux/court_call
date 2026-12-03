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
