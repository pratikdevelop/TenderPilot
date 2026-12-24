#!/bin/sh
set -eu

# A Render persistent disk is mounted after the image is built and may not
# retain the ownership set by the Dockerfile.
mkdir -p /app/media
chown tenderpilot:tenderpilot /app/media

# Never run Django, migrations or Gunicorn as root.
exec gosu tenderpilot "$@"
