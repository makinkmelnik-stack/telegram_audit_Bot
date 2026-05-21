"""
Celery application instance.

Import this module to get the configured Celery app:

    from src.tasks.celery_app import celery_app
"""
from celery import Celery
from celery.schedules import crontab

from src.core.config import settings

celery_app = Celery(
    "shopauditbot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "src.tasks.audit_task",
        "src.tasks.scheduler",
        "src.tasks.expire_subscriptions",
    ],
)

celery_app.conf.update(
    # Serialisation
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Reliability
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Visibility
    task_track_started=True,
    result_expires=86_400,          # keep results for 24 hours
    # Timeouts: audit tasks can run for up to 2 hours on huge catalogs
    task_soft_time_limit=6_600,     # SoftTimeLimitExceeded at 110 min
    task_time_limit=7_200,          # hard kill at 120 min
)

# ── Celery Beat schedule ──────────────────────────────────────────────────────
celery_app.conf.beat_schedule = {
    # Check for due scheduled audits every 15 minutes
    "dispatch-scheduled-audits": {
        "task": "tasks.dispatch_scheduled_audits",
        "schedule": crontab(minute="*/15"),
        "options": {"expires": 14 * 60},  # discard if not started within 14 min
    },
    # Expire overdue subscriptions and downgrade user roles every 6 hours
    "expire-subscriptions": {
        "task": "tasks.expire_subscriptions",
        "schedule": crontab(hour="*/6"),
        "options": {"expires": 5 * 60},   # discard if not started within 5 min
    },
}
