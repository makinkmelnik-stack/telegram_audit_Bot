#!/usr/bin/env bash
# =============================================================================
# ShopAuditBot — Server-side deployment script
#
# Expected environment variables (set by the CI pipeline or .env):
#   IMAGE_TAG       — Docker image tag to deploy (git SHA)
#   DOCKER_USERNAME — Docker Hub username
#
# Layout on the server:
#   /opt/shopauditbot/
#     docker-compose.prod.yml
#     .env.prod               ← secrets (never committed to git)
#     scripts/deploy.sh       ← this file
#   /var/www/shopauditbot/
#     admin/                  ← built React panel (nginx serves this)
# =============================================================================

set -euo pipefail

APP_DIR="/opt/shopauditbot"
COMPOSE_FILE="${APP_DIR}/docker-compose.prod.yml"
ENV_FILE="${APP_DIR}/.env.prod"
IMAGE="${DOCKER_USERNAME}/shopauditbot"
FULL_IMAGE="${IMAGE}:${IMAGE_TAG}"

echo "==> [deploy] Starting deployment of ${FULL_IMAGE}"

# ── 1. Pull the new image ─────────────────────────────────────────────────────
echo "==> [deploy] Pulling image..."
docker pull "${FULL_IMAGE}"
docker tag  "${FULL_IMAGE}" "${IMAGE}:latest"

# ── 2. Run database migrations ────────────────────────────────────────────────
echo "==> [deploy] Running Alembic migrations..."
docker run --rm \
  --env-file "${ENV_FILE}" \
  --network host \
  "${FULL_IMAGE}" \
  alembic upgrade head

# ── 3. Rolling restart — bot, API, workers ───────────────────────────────────
# Pull config from docker-compose.prod.yml; IMAGE_TAG is used in the compose
# file as a build arg / image tag override.
echo "==> [deploy] Restarting services..."

export IMAGE_TAG
export DOCKER_USERNAME

docker compose \
  --file "${COMPOSE_FILE}" \
  --env-file "${ENV_FILE}" \
  up -d \
  --no-build \
  --remove-orphans \
  --pull never   # we already pulled the image above

# ── 4. Wait for API container to be healthy ───────────────────────────────────
echo "==> [deploy] Waiting for API health..."
RETRIES=12
for i in $(seq 1 ${RETRIES}); do
  STATUS=$(docker inspect --format='{{.State.Health.Status}}' shopauditbot-api 2>/dev/null || echo "starting")
  echo "    attempt ${i}/${RETRIES}: ${STATUS}"
  if [ "${STATUS}" = "healthy" ]; then
    break
  fi
  if [ "${i}" -eq "${RETRIES}" ]; then
    echo "ERROR: API container did not become healthy in time"
    docker logs --tail=50 shopauditbot-api
    exit 1
  fi
  sleep 5
done

# ── 5. Prune old images to save disk space ───────────────────────────────────
echo "==> [deploy] Pruning dangling images..."
docker image prune -f

echo "==> [deploy] Done. Running image: ${FULL_IMAGE}"
