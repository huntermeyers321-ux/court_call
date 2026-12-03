# Court Call - pickleball league manager

Django web app built for Rachel Carter, Director of Pickleball at Waco Regional
Tennis Center (MIS 4357 Django Project II, Baylor University, fall 2026).

Rachel's problem: the league software she uses (Swish) caps how many games a
league can play, won't let her pick which courts to use, and forces her to run
everything from her phone. Court Call lets her set the three numbers that
matter (players, games, courts), builds the round robin for her, hands out
join codes, and lets players enter their own scores from the court.

## What it does

**Admin side** (Rachel and any co-admins she adds)
- Log in; add as many co-administrators as she wants, all with equal rights.
- Create a league: level (Beginner / Intermediate / Advanced), division
  (Women's, Men's, Mixed, Scramble), courts allowed, points to win, and how many
  weeks it runs with games per team each week.
- Type in player names (players never need accounts). Pair players into teams,
  or let the app pair them in order. Scrambles skip teams: individuals rotate
  partners.
- Build the schedule for each week with one click: everyone plays everyone,
  repeated if the games-per-team number is higher than the number of
  opponents, spread across the allowed courts in time slots.
- Lock a week's scores so nobody changes them a week later; admins can still
  fix a score.
- Each league gets a **join code** (players) and a **spectator code**
  (read only). Codes never contain 0/O or 1/I/L and are not case sensitive.

**Player side** (no login)
- Enter the join code, see your court and opponent for every round, enter the
  score when the game ends.
- Standings update instantly: ranked by wins and losses, then total points,
  then point differential.

**Spectator side**: same page, read only.

Mobile-first layout (Bootstrap 5), teal and yellow, no red.

## How the code is organised

```
pickleball_league/   Django project settings and root urls
leagues/
  models.py          League, Player, Team, Session (a week), Match
  services/
    codes.py         join / spectator code generator
    scheduling.py    round robin + court packing, scramble pairing
    standings.py     ranking rules
  views.py           public (code entry, play page, score entry) and admin views
  forms.py           league / players / teams / week / score / admin forms
  templates/leagues/ Bootstrap templates (_schedule.html and _standings.html are shared)
  management/commands/
    seed_demo.py     loads three sample leagues
    ensure_admin.py  creates the owner login from env vars on Render
  tests.py           15 tests: codes, round robin, scramble, standings, views
static/css/app.css   theme
start.sh             Render start command (migrate, ensure_admin, seed_demo, gunicorn)
```

## Run it locally

```
py -3.11 -m venv pb_venv
pb_venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo
python manage.py runserver
```

Then open http://127.0.0.1:8000/ and use a join code printed by `seed_demo`,
or log in at /login/.

Run the tests with `python manage.py test`.

## Deploy on Render

Web service from this repo, Python 3.11.
- Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Start command: `bash start.sh`
- Environment variables: `PYTHON_VERSION=3.11.9`, `DEBUG=0`, `SECRET_KEY=<anything long>`,
  `ADMIN_USERNAME=<owner login>`, `ADMIN_PASSWORD=<owner password>`

The free tier has no persistent disk, so the SQLite database resets on each
deploy; `start.sh` re-creates the admin and the demo leagues every time.
