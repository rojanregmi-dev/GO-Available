import logging
import time
from datetime import timedelta
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, close_old_connections, connection
from django.utils import timezone
from django.conf import settings
from redis import RedisError
from api.live import publish_event
from api.models import WakeupRetry
from goa_runtime.observability import metric


@transaction.atomic
def dispatch():
    job = (
        WakeupRetry.objects.select_for_update(skip_locked=True)
        .filter(due__lte=timezone.now())
        .order_by("due")
        .first()
    )
    if not job:
        return False
    try:
        publish_event(job.recipients, job.event)
    except (RedisError, ValueError):
        job.attempts += 1
        if job.attempts < 8:
            job.due = timezone.now() + timedelta(seconds=2**job.attempts)
            job.save()
            return True
        metric("dropped")
        logging.getLogger("api").error("Live wakeup expired after eight retries")
    job.delete()
    return True


class Command(BaseCommand):
    help = "Retry failed Redis inbox wakeups. Messages remain in PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        if not settings.REDIS_URL:
            raise CommandError("REDIS_URL is required")
        while True:
            close_old_connections()
            try:
                worked = dispatch()
            finally:
                connection.close()
            metric("wakeup_queue", WakeupRetry.objects.count(), "g")
            if options["once"]:
                return
            if not worked:
                time.sleep(1)
