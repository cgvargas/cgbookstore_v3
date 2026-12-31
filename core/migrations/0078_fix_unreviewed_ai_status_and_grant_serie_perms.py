# Generated manually for safe non-destructive data migration

from django.conf import settings
from django.db import migrations


def fix_unreviewed_ai_and_grant_serie_perms(apps, schema_editor):
    """
    1. Análises de IA marcadas como 'approved' sem revisor humano (ai_reviewed_by IS NULL)
       voltam para 'pending_review' ('Gerado por IA — Pendente de Revisão').
    2. Concede permissões de Serie (add/change/view, nunca delete) aos usuários staff
       que já possuem as permissões equivalentes de Book (ex.: dbit_admin).
    """
    Book = apps.get_model('core', 'Book')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Permission = apps.get_model('auth', 'Permission')
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)

    # 1. Reverter aprovações automáticas sem revisor humano para 'pending_review'
    Book.objects.filter(
        ai_analysis_status='approved',
        ai_reviewed_by__isnull=True,
    ).update(ai_analysis_status='pending_review')

    # 2. Garantir permissões de Serie espelhando Book (add/change/view, sem delete)
    serie_ct, _ = ContentType.objects.get_or_create(
        app_label='core',
        model='serie',
    )
    book_ct = ContentType.objects.filter(app_label='core', model='book').first()
    if not book_ct:
        return

    serie_perms = {}
    labels = {
        'add': 'Can add Série',
        'change': 'Can change Série',
        'view': 'Can view Série',
    }
    for action, name in labels.items():
        perm, _ = Permission.objects.get_or_create(
            content_type=serie_ct,
            codename=f'{action}_serie',
            defaults={'name': name},
        )
        serie_perms[action] = perm

    book_perms = {
        p.codename: p
        for p in Permission.objects.filter(
            content_type=book_ct,
            codename__in=['add_book', 'change_book', 'view_book'],
        )
    }

    staff_users = User.objects.filter(is_staff=True, is_superuser=False, is_active=True)
    for user in staff_users:
        user_perm_ids = set(user.user_permissions.values_list('id', flat=True))
        for action in ('add', 'change', 'view'):
            book_perm = book_perms.get(f'{action}_book')
            if book_perm and book_perm.id in user_perm_ids:
                user.user_permissions.add(serie_perms[action])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0077_backfill_book_publication_ai_status_and_clean_sections'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.RunPython(
            fix_unreviewed_ai_and_grant_serie_perms,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
