"""
exams/management/commands/generate_leaderboard.py

Rebuilds the Leaderboard table from Result data. Intended to be run
on a schedule (e.g. daily via cron / Celery beat):

    python manage.py generate_leaderboard

This recomputes weekly, monthly, and all-time rankings based on each
student's best percentage score across all attempts in the period.
"""
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db.models import Max
from django.utils import timezone
from exams.models import Result, Leaderboard


class Command(BaseCommand):
    help = "Rebuild weekly/monthly/all-time leaderboards from Result data."

    def handle(self, *args, **options):
        now = timezone.now().date()
        periods = {
            'weekly': now - timedelta(days=7),
            'monthly': now - timedelta(days=30),
            'all_time': None,
        }

        for period_name, start_date in periods.items():
            Leaderboard.objects.filter(period=period_name).delete()

            qs = Result.objects.all()
            if start_date:
                qs = qs.filter(created_at__date__gte=start_date)

            best_per_student = (
                qs.values('student')
                  .annotate(best=Max('percentage'))
                  .order_by('-best')
            )

            entries = []
            for rank, row in enumerate(best_per_student, start=1):
                entries.append(Leaderboard(
                    period=period_name,
                    student_id=row['student'],
                    score=row['best'],
                    rank=rank,
                    period_start=start_date or now,
                    period_end=now,
                ))
            Leaderboard.objects.bulk_create(entries)
            self.stdout.write(self.style.SUCCESS(
                f"{period_name}: {len(entries)} leaderboard entries generated."
            ))
