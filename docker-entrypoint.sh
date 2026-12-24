#!/bin/sh
set -eu

# A Render persistent disk is mounted after the image is built, so its mount
# directory may not retain the ownership set in the Dockerfile.
mkdir -p /app/media
chown tenderpilot:tenderpilot /app/media

# Never run Django, migrations, or Celery as root.
exec gosu tenderpilot "$@"
