"""
Configuração modular do Django Admin.
Cada model tem seu próprio arquivo admin para melhor organização.
"""

from .category_admin import CategoryAdmin
from .author_admin import AuthorAdmin
from .serie_admin import SerieAdmin
from .book_admin import BookAdmin
from .video_admin import VideoAdmin
from .section_admin import SectionAdmin
from .event_admin import EventAdmin
from .banner_admin import BannerAdmin
from .featured_author_settings_admin import FeaturedAuthorSettingsAdmin
from .weekly_chronicle_admin import WeeklyChronicleAdmin
from .image_rights_admin import ImageRightsRecordAdmin, ImageRightsRecordInline
from .copyright_takedown_admin import CopyrightTakedownRequestAdmin
from .image_rights_audit_log_admin import ImageRightsAuditLogAdmin, ImageRightsAuditLogInline
from .institutional_source_admin import InstitutionalSourceAdmin
from .literary_universe_admin import (
    LiteraryUniverseAdmin,
    UniverseContentItemAdmin,
    UniverseBannerAdmin,
    UniverseReadingOrderAdmin,
    UniverseTimelineEventAdmin,
    UniverseFAQAdmin,
    UniverseCharacterAdmin,
    UniverseCollectionAdmin,
)

__all__ = [
    'CategoryAdmin',
    'AuthorAdmin',
    'SerieAdmin',
    'BookAdmin',
    'VideoAdmin',
    'SectionAdmin',
    'EventAdmin',
    'BannerAdmin',
    'FeaturedAuthorSettingsAdmin',
    'WeeklyChronicleAdmin',
    'ImageRightsRecordAdmin',
    'ImageRightsRecordInline',
    'CopyrightTakedownRequestAdmin',
    'ImageRightsAuditLogAdmin',
    'ImageRightsAuditLogInline',
    'LiteraryUniverseAdmin',
    'UniverseContentItemAdmin',
    'UniverseBannerAdmin',
    'UniverseReadingOrderAdmin',
    'UniverseTimelineEventAdmin',
    'UniverseFAQAdmin',
    'UniverseCharacterAdmin',
    'UniverseCollectionAdmin',
]

# URLs customizadas para Google Books
from django.urls import path
from django.contrib import admin as django_admin
from core.views import google_books_views

# Salvar referência original
_original_get_urls = django_admin.site.get_urls

def get_urls():
    custom_urls = [
        path('google-books/search/',
             google_books_views.google_books_search,
             name='google_books_search'),
        path('google-books/import/<str:google_book_id>/',
             google_books_views.google_books_import,
             name='google_books_import'),
    ]
    return custom_urls + _original_get_urls()

django_admin.site.get_urls = get_urls


# Dashboard personalizada
from core.views.dashboard_view import admin_dashboard
from django.views.generic import RedirectView

# Adicionar URL da dashboard e redirecionar index
_original_get_urls_2 = django_admin.site.get_urls

def get_urls_with_dashboard():
    from django.urls import path
    custom_urls = [
        path('', admin_dashboard, name='index'),  # ✅ Substitui a home padrão
        path('dashboard/', admin_dashboard, name='dashboard'),  # ✅ Mantém URL alternativa
    ]
    return custom_urls + _original_get_urls_2()

django_admin.site.get_urls = get_urls_with_dashboard