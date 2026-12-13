#!/bin/sh
set -eu

if [ "$1" = "gunicorn" ]; then
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
    if [ "${DEMO_SEED:-False}" = "True" ] || [ "${DEMO_SEED:-False}" = "true" ]; then
        python manage.py seed_vr_data --if-empty
    fi
fi

exec "$@"
