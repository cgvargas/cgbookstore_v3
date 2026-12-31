from django.db import migrations


def cleanup_zero_xp_rankings_and_top10_badges(apps, schema_editor):
    MonthlyRanking = apps.get_model('accounts', 'MonthlyRanking')
    Badge = apps.get_model('accounts', 'Badge')
    UserBadge = apps.get_model('accounts', 'UserBadge')

    # 1. Recalcular posições garantindo rank_position = 0 para contas sem XP/atividade no mês
    periods = MonthlyRanking.objects.values_list('month', 'year').distinct()
    for month, year in periods:
        rankings = MonthlyRanking.objects.filter(
            month=month, year=year
        ).select_related('user').order_by('-total_score', '-total_xp', 'user__username')
        position = 1
        for ranking in rankings:
            is_eligible = ranking.total_score > 0 and (
                ranking.total_xp > 0
                or ranking.books_read > 0
                or ranking.pages_read > 0
                or ranking.reviews_written > 0
                or ranking.achievements_earned > 0
            )
            new_pos = position if is_eligible else 0
            if is_eligible:
                position += 1
            if ranking.rank_position != new_pos:
                ranking.rank_position = new_pos
                ranking.save(update_fields=['rank_position'])

    # 2. Revogar badges de ranking (ex.: "Top 10 do Mês") concedidos indevidamente a contas sem colocação válida
    for badge in Badge.objects.all():
        reqs = badge.requirements_json or {}
        if 'ranking_position' not in reqs:
            continue
        threshold = reqs['ranking_position']
        for user_badge in UserBadge.objects.filter(badge=badge).select_related('user'):
            has_valid_rank = MonthlyRanking.objects.filter(
                user=user_badge.user,
                rank_position__gt=0,
                rank_position__lte=threshold,
                total_score__gt=0,
            ).exists()
            if not has_valid_rank:
                user_badge.delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0021_alter_userprofile_theme_preference'),
    ]

    operations = [
        migrations.RunPython(
            cleanup_zero_xp_rankings_and_top10_badges,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
