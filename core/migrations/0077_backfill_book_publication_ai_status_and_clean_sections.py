# Generated manually for safe non-destructive data migration

from django.db import migrations
from django.db.models import Q


LEGACY_TO_PT_SECTIONS = {
    'featured books': ['Destaques', 'Livros em Destaque'],
    'new releases': ['Lançamentos', 'Lancamentos'],
    'bestsellers': ['Mais Vendidos'],
}


def backfill_books_and_clean_legacy_sections(apps, schema_editor):
    """
    1. Preserva todos os livros existentes como publicados ('published').
    2. Marca análises de IA já existentes como 'approved' (as vazias seguem 'not_generated').
    3. Migra itens das seções legadas em inglês para equivalentes em português (se existirem)
       e desativa as opções legadas sem excluir dados nem quebrar vínculos.
    """
    Book = apps.get_model('core', 'Book')
    Section = apps.get_model('core', 'Section')
    SectionItem = apps.get_model('core', 'SectionItem')

    # 1. Todos os livros já existentes continuam publicados após a migração
    Book.objects.all().update(status_publicacao='published')

    # 2. Livros existentes que já possuíam análise de IA persistida continuam exibindo até re-revisão
    Book.objects.filter(
        (Q(ai_review__isnull=False) & ~Q(ai_review={}))
        | (Q(ai_expanded_analysis__isnull=False) & ~Q(ai_expanded_analysis={}))
    ).update(ai_analysis_status='approved')

    # 3. Migrar e desativar seções legadas em inglês ('Featured Books', 'New Releases', 'Bestsellers')
    for legacy_lower, pt_candidates in LEGACY_TO_PT_SECTIONS.items():
        legacy_sections = Section.objects.filter(title__iexact=legacy_lower)
        if not legacy_sections.exists():
            continue

        target_pt_section = None
        for pt_title in pt_candidates:
            target_pt_section = Section.objects.filter(
                title__iexact=pt_title,
                active=True,
                content_type__in=['books', 'mixed'],
            ).first()
            if target_pt_section:
                break

        if not target_pt_section:
            for pt_title in pt_candidates:
                target_pt_section = Section.objects.filter(
                    title__iexact=pt_title,
                    content_type__in=['books', 'mixed'],
                ).first()
                if target_pt_section:
                    break

        for legacy_sec in legacy_sections:
            if target_pt_section and target_pt_section.pk != legacy_sec.pk:
                for item in SectionItem.objects.filter(section=legacy_sec).order_by('order', 'id'):
                    already_exists = SectionItem.objects.filter(
                        section=target_pt_section,
                        content_type_id=item.content_type_id,
                        object_id=item.object_id,
                    ).exists()
                    if not already_exists:
                        item.section = target_pt_section
                        item.save(update_fields=['section'])
                    else:
                        item.active = False
                        item.save(update_fields=['active'])

            if legacy_sec.active:
                legacy_sec.active = False
                legacy_sec.save(update_fields=['active'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0076_serie_book_ai_analysis_status_book_ai_reviewed_at_and_more'),
    ]

    operations = [
        migrations.RunPython(
            backfill_books_and_clean_legacy_sections,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
