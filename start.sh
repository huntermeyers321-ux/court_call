#!/bin/bash
# Render start command: bash start.sh

# Apply migrations
python manage.py migrate

# Create the owner admin login if ADMIN_USERNAME / ADMIN_PASSWORD are set in Render
python manage.py ensure_admin

# Load demo leagues the first time (harmless if they already exist)
python manage.py seed_demo

# Start the web server
gunicorn pickleball_league.wsgi:application
