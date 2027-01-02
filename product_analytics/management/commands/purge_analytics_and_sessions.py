"""
Comando de manutenção para remover sessões Django expiradas e dados brutos
antigos de Product Analytics (mantendo DailyMetricSnapshot intacto).

Uso:
    python manage.py purge_analytics_and_sessions --days 30
    python manage.py purge_analytics_and_sessions --days 30 --dry-run
"""
from datetime import timedelta

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from product_analytics.models import AnalyticsSession, ProductEvent


class Command(BaseCommand):
    help = (
        "Remove sessões expiradas do Django e eventos/sessões de Product Analytics "
        "mais antigos que N dias (padrão: 30)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=30,
            help="Dias de retenção para ProductEvent e AnalyticsSession (padrão: 30).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Apenas contabiliza os registros elegíveis sem deletar nada.",
        )

    def handle(self, *args, **options):
        days = max(1, options["days"])
        dry_run = options["dry_run"]
        now = timezone.now()
        cutoff = now - timedelta(days=days)

        expired_sessions_qs = Session.objects.filter(expire_date__lt=now)
        old_events_qs = ProductEvent.objects.filter(created_at__lt=cutoff)
        old_analytics_sessions_qs = AnalyticsSession.objects.filter(started_at__lt=cutoff)

        if dry_run:
            self.stdout.write(
                f"[DRY-RUN] Retenção={days}d | "
                f"django_session expiradas={expired_sessions_qs.count()} | "
                f"product_events={old_events_qs.count()} | "
                f"analytics_sessions={old_analytics_sessions_qs.count()}"
            )
            return

        with transaction.atomic():
            deleted_django_sessions, _ = expired_sessions_qs.delete()
            deleted_events, _ = old_events_qs.delete()
            # Desvincula eventual evento recente que aponte para sessão antiga
            ProductEvent.objects.filter(session__in=old_analytics_sessions_qs).update(
                session=None
            )
            deleted_analytics_sessions, _ = old_analytics_sessions_qs.delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Limpeza concluída (retenção={days}d): "
                f"{deleted_django_sessions} sessões Django, "
                f"{deleted_events} eventos de analytics e "
                f"{deleted_analytics_sessions} sessões de analytics removidos."
            )
        )
