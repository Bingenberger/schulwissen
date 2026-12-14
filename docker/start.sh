#!/bin/sh
# Migrationen explizit vor dem Start: manage.py platform_migrate
set -e

exec gunicorn -c /app/docker/gunicorn.conf.py schulwissen.wsgi:anwendung
