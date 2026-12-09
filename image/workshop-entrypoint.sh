#!/bin/bash
# Starts the workshop setup in the background, then OpenSearch as usual.
set -euo pipefail

# On arm64 (Apple Silicon), PyTorch's OpenMP library must load when the process
# starts; loaded later, it fails with "cannot allocate memory in static TLS block".
if [ "$(uname -m)" = aarch64 ]; then
  gomp=$(ls /usr/share/opensearch/data/ml_cache/pytorch/*/libgomp*.so* 2>/dev/null | head -1 || true)
  if [ -n "$gomp" ]; then
    export LD_PRELOAD="$gomp"
  fi
fi

/usr/share/opensearch/workshop/setup.sh &
exec /usr/share/opensearch/infino-entrypoint.sh "$@"
