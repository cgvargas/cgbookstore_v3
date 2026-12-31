# Generated manually for safe non-destructive data migration

from django.conf import settings
from django.db import migrations
from django.db.models import Q


ALLOWED_DBIT_CORE_MODELS = (
    'author',
    'banner',
    'book',
    'category',
    'event',
    'imagerightsrecord',
    'serie',
)


def restrict_dbit_admin_and_reset_unreviewed_ai(apps, schema_editor):
    """
    1. Restringe estritamente o usuário staff 'dbit_admin' (se existir e não for superuser):
       - Remove de qualquer grupo amplo (ex.: 'Prime').
       - Mantém is_staff=True, is_superuser=False.
       - Define user_permissions apenas com add/change/view dos 7 modelos permitidos do Core
         (Author, Banner, Book, Category, Event, ImageRightsRecord, Serie), SEM delete.
    2. Reverte para 'pending_review' análises de IA aprovadas sem revisor humano,
       incluindo o livro ID 524 (Fúria Vermelha) e qualquer aprovação automática por dbit_admin.
    """
    Book = apps.get_model('core', 'Book')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Permission = apps.get_model('auth', 'Permission')
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)

    # 1. Restringir escopo de dbit_admin
    dbit_user = User.objects.filter(username='dbit_admin').first()
    if dbit_user and not dbit_user.is_superuser:
        dbit_user.groups.clear()
        if not dbit_user.is_staff:
            dbit_user.is_staff = True
            dbit_user.save(update_fields=['is_staff'])

        allowed_perm_ids = []
        for model_code in ALLOWED_DBIT_CORE_MODELS:
            ct, _ = ContentType.objects.get_or_create(app_label='core', model=model_code)
            for action in ('add', 'change', 'view'):
                perm, _ = Permission.objects.get_or_create(
                    content_type=ct,
                    codename=f'{action}_{model_code}',
                    defaults={'name': f'Can {action} {model_code}'},
                )
                allowed_perm_ids.append(perm.id)

        dbit_user.user_permissions.set(allowed_perm_ids)

    # 2. Reverter análises de IA sem revisão humana explícita (incluindo ID 524)
    reset_filter = Q(ai_analysis_status='approved', ai_reviewed_by__isnull=True) | Q(
        pk=524,
        ai_analysis_status='approved',
    )
    if dbit_user:
        reset_filter |= Q(ai_analysis_status='approved', ai_reviewed_by_id=dbit_user.pk)

    Book.objects.filter(reset_filter).update(
        ai_analysis_status='pending_review',
        ai_reviewed_by=None,
        ai_reviewed_at=None,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0078_fix_unreviewed_ai_status_and_grant_serie_perms'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.RunPython(
            restrict_dbit_admin_and_reset_unreviewed_ai,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
