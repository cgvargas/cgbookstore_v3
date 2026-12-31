"""
Models do app Core.
Estrutura modular para facilitar manutenção e escalabilidade.
"""

from .category import Category
from .author import Author
from .author_work import AuthorWork
from .serie import Serie
from .book import Book
from .video import Video
from .section import Section
from .section_item import SectionItem
from .event import Event
from .banner import Banner
from .featured_author_settings import FeaturedAuthorSettings
from .image_rights import ImageRightsRecord
from .copyright_takedown import CopyrightTakedownRequest
from .image_rights_audit_log import ImageRightsAuditLog
from .image_rights_research import ImageRightsResearchResult
from .institutional_source import InstitutionalSource
from .weekly_chronicle import WeeklyChronicle
from .literary_universe import (
    LiteraryUniverse,
    UniverseContentItem,
    UniverseBanner,
    UniverseReadingOrder,
    UniverseTimelineEvent,
    UniverseFAQ,
    UniverseCharacter,
    UniverseCollection,
)

__all__ = [
    'Category',
    'Author',
    'AuthorWork',
    'Serie',
    'Book',
    'Video',
    'Section',
    'SectionItem',
    'Event',
    'Banner',
    'FeaturedAuthorSettings',
    'ImageRightsRecord',
    'CopyrightTakedownRequest',
    'ImageRightsAuditLog',
    'ImageRightsResearchResult',
    'InstitutionalSource',
    'WeeklyChronicle',
    'LiteraryUniverse',
    'UniverseContentItem',
    'UniverseBanner',
    'UniverseReadingOrder',
    'UniverseTimelineEvent',
    'UniverseFAQ',
    'UniverseCharacter',
    'UniverseCollection',
]
