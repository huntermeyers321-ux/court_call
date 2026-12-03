"""Join / spectator code generator.

Rachel's complaint about Swish: people type 0 for O and the code is case
sensitive. So we drop 0, O, 1, I and L from the alphabet, always store codes
in upper case, and look them up case-insensitively.
"""
import secrets

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6


def random_code(length=CODE_LENGTH):
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def normalize_code(raw):
    """What the user typed -> what we store (upper case, no spaces or dashes)."""
    return (raw or "").strip().upper().replace(" ", "").replace("-", "")


def generate_code(model, *fields):
    """Return a code not already used in any of the given model fields."""
    while True:
        code = random_code()
        taken = False
        for field in fields:
            if model.objects.filter(**{field: code}).exists():
                taken = True
                break
        if not taken:
            return code
