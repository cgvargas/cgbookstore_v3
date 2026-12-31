"""
View para Dashboard Admin personalizada.
Respeita estritamente as permissões de cada usuário staff.
"""

from datetime import timedelta

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import render
from django.utils import timezone

from core.models import Author, Book, Category, Event, Section, Video
from core.utils.admin_permissions import user_can_add_model, user_can_view_model

User = get_user_model()

# Importar modelos do Finance
try:
    from finance.models import Campaign, CampaignGrant, Order, Subscription
except ImportError:
    Subscription = None
    Campaign = None
    CampaignGrant = None
    Order = None

# Importar modelos do New Authors
try:
    from new_authors.models import AuthorBook, Chapter, EmergingAuthor
except ImportError:
    EmergingAuthor = None
    AuthorBook = None
    Chapter = None

# Importar modelos do Chatbot Literário
try:
    from chatbot_literario.models import ChatbotKnowledge, ChatMessage, ChatSession
except ImportError:
    ChatSession = None
    ChatMessage = None
    ChatbotKnowledge = None

# Importar modelos do News (Jornal Literário)
try:
    from news.models import Article, Category as NewsCategory, Newsletter, Quiz
except ImportError:
    Article = None
    Quiz = None
    NewsCategory = None
    Newsletter = None


@staff_member_required
def admin_dashboard(request):
    """
    Dashboard personalizada do admin com estatísticas e gráficos
    filtrados de acordo com as permissões do usuário autenticado.
    """
    user = request.user
    now = timezone.now()

    admin_perms = {
        # Core
        'can_view_book': user_can_view_model(user, 'core', 'book'),
        'can_add_book': user_can_add_model(user, 'core', 'book'),
        'can_view_author': user_can_view_model(user, 'core', 'author'),
        'can_add_author': user_can_add_model(user, 'core', 'author'),
        'can_view_category': user_can_view_model(user, 'core', 'category'),
        'can_view_event': user_can_view_model(user, 'core', 'event'),
        'can_add_event': user_can_add_model(user, 'core', 'event'),
        'can_view_section': user_can_view_model(user, 'core', 'section'),
        'can_add_section': user_can_add_model(user, 'core', 'section'),
        'can_view_video': user_can_view_model(user, 'core', 'video'),
        'can_add_video': user_can_add_model(user, 'core', 'video'),
        'can_view_image_rights': user_can_view_model(user, 'core', 'imagerightsrecord'),
        'can_edit_image_rights': user.is_superuser or user.has_perm('core.change_imagerightsrecord'),
        'can_view_image_rights_log': user_can_view_model(user, 'core', 'imagerightsauditlog'),
        # Auth
        'can_view_user': user_can_view_model(user, 'auth', 'user'),
        # Finance
        'can_view_subscription': user_can_view_model(user, 'finance', 'subscription'),
        'can_view_campaign': user_can_view_model(user, 'finance', 'campaign'),
        'can_add_campaign': user_can_add_model(user, 'finance', 'campaign'),
        'can_view_campaigngrant': user_can_view_model(user, 'finance', 'campaigngrant'),
        # New Authors
        'can_view_new_authors': (
            user_can_view_model(user, 'new_authors', 'authorbook')
            or user_can_view_model(user, 'new_authors', 'emergingauthor')
        ),
        'can_add_authorbook': user_can_add_model(user, 'new_authors', 'authorbook'),
        # News
        'can_view_news': (
            user_can_view_model(user, 'news', 'article')
            or user_can_view_model(user, 'news', 'quiz')
        ),
        'can_view_article': user_can_view_model(user, 'news', 'article'),
        'can_add_article': user_can_add_model(user, 'news', 'article'),
        'can_add_quiz': user_can_add_model(user, 'news', 'quiz'),
        # Chatbot
        'can_view_chat_session': user_can_view_model(user, 'chatbot_literario', 'chatsession'),
        'can_view_chatbot_knowledge': user_can_view_model(user, 'chatbot_literario', 'chatbotknowledge'),
        'can_add_chatbot_knowledge': user_can_add_model(user, 'chatbot_literario', 'chatbotknowledge'),
        # Analytics e Relatórios
        'can_view_product_analytics': (
            user_can_view_model(user, 'product_analytics', 'analyticssession')
            or user_can_view_model(user, 'product_analytics', 'productevent')
            or user_can_view_model(user, 'product_analytics', 'dailymetricsnapshot')
        ),
    }
    admin_perms['can_view_reports'] = any([
        admin_perms['can_view_book'],
        admin_perms['can_view_author'],
        admin_perms['can_view_video'],
        admin_perms['can_view_event'],
        admin_perms['can_view_subscription'],
    ])
    admin_perms['has_any_chart'] = any([
        admin_perms['can_view_book'],
        admin_perms['can_view_event'],
        admin_perms['can_view_subscription'],
        admin_perms['can_view_user'],
    ])

    # Estatísticas básicas (somente para modelos autorizados)
    stats = {}
    cover_stats = {}
    books_by_category = []
    recent_books = []
    avg_rating = 0
    recent_books_count = 0

    if admin_perms['can_view_book']:
        total_books = Book.objects.count()
        stats['total_books'] = total_books
        books_with_cover = Book.objects.filter(cover_image__isnull=False).exclude(cover_image='').count()
        books_without_cover = total_books - books_with_cover
        books_from_google = Book.objects.exclude(Q(google_books_id='') | Q(google_books_id__isnull=True)).count()
        cover_stats = {
            'with_cover': books_with_cover,
            'without_cover': books_without_cover,
            'from_google': books_from_google,
            'percentage': round((books_with_cover / total_books * 100), 1) if total_books > 0 else 0,
        }
        books_by_category = Category.objects.annotate(
            book_count=Count('books')
        ).order_by('-book_count')[:10]
        recent_books = Book.objects.select_related('author', 'category').order_by('-id')[:5]
        avg_val = Book.objects.aggregate(avg=Avg('average_rating'))['avg']
        avg_rating = round(avg_val, 1) if avg_val else 0
        recent_books_count = Book.objects.filter(
            id__gte=Book.objects.order_by('-id').first().id - 30
        ).count() if Book.objects.exists() else 0

    if admin_perms['can_view_author']:
        stats['total_authors'] = Author.objects.count()
    if admin_perms['can_view_category']:
        stats['total_categories'] = Category.objects.count()
    if admin_perms['can_view_section']:
        stats['total_sections'] = Section.objects.filter(active=True).count()
    if admin_perms['can_view_video']:
        stats['total_videos'] = Video.objects.count()

    event_stats = {}
    upcoming_events = []
    if admin_perms['can_view_event']:
        stats['total_events'] = Event.objects.count()
        events_upcoming = Event.objects.filter(start_date__gt=now, active=True).count()
        events_happening = Event.objects.filter(
            start_date__lte=now,
            end_date__gte=now,
            active=True
        ).count()
        events_finished = Event.objects.filter(end_date__lt=now).count()
        event_stats = {
            'upcoming': events_upcoming,
            'happening': events_happening,
            'finished': events_finished,
        }
        upcoming_events = Event.objects.filter(
            start_date__gt=now,
            active=True
        ).order_by('start_date')[:3]

    # ============================================
    # ESTATÍSTICAS DO FINANCE MODULE
    # ============================================
    finance_stats = {}
    campaign_stats = {}
    recent_subscriptions = []
    active_campaigns = []
    subscription_chart_data = []
    cancellation_data = []

    if Subscription and admin_perms['can_view_subscription']:
        total_subscriptions = Subscription.objects.count()
        active_subscriptions = Subscription.objects.filter(
            status='ativa',
            expiration_date__gte=now
        ).count()
        from accounts.models import UserProfile
        premium_users = UserProfile.objects.filter(is_premium=True).count()
        total_revenue = Subscription.objects.filter(
            status='ativa'
        ).aggregate(total=Sum('price'))['total'] or 0

        finance_stats = {
            'total_subscriptions': total_subscriptions,
            'active_subscriptions': active_subscriptions,
            'premium_users': premium_users,
            'total_revenue': total_revenue,
        }
        recent_subscriptions = Subscription.objects.select_related('user').order_by('-created_at')[:5]

        for i in range(6):
            month_start = now - timedelta(days=30 * (5 - i))
            month_end = now - timedelta(days=30 * (4 - i))
            sub_count = Subscription.objects.filter(
                created_at__gte=month_start,
                created_at__lt=month_end
            ).count()
            subscription_chart_data.append({
                'month': month_start.strftime('%b/%y'),
                'count': sub_count,
            })
            cancel_count = Subscription.objects.filter(
                status='cancelada',
                updated_at__gte=month_start,
                updated_at__lt=month_end
            ).count()
            cancellation_data.append({
                'month': month_start.strftime('%b/%y'),
                'count': cancel_count,
            })

    if Campaign and admin_perms['can_view_campaign']:
        campaign_stats['total_campaigns'] = Campaign.objects.count()
        campaign_stats['active_campaigns'] = Campaign.objects.filter(
            status='active',
            start_date__lte=now,
            end_date__gte=now
        ).count()
        active_campaigns = Campaign.objects.filter(
            status='active',
            start_date__lte=now,
            end_date__gte=now
        ).order_by('-created_at')[:5]

    if CampaignGrant and admin_perms['can_view_campaigngrant']:
        campaign_stats['total_grants'] = CampaignGrant.objects.count()
        campaign_stats['active_grants'] = CampaignGrant.objects.filter(
            is_active=True,
            expires_at__gte=now
        ).count()

    # ============================================
    # ESTATÍSTICAS DE USUÁRIOS (CADASTRADOS)
    # ============================================
    user_registration_data = []
    if admin_perms['can_view_user']:
        for i in range(6):
            month_start = now - timedelta(days=30 * (5 - i))
            month_end = now - timedelta(days=30 * (4 - i))
            count = User.objects.filter(
                date_joined__gte=month_start,
                date_joined__lt=month_end
            ).count()
            user_registration_data.append({
                'month': month_start.strftime('%b/%y'),
                'count': count,
            })

    # ============================================
    # ESTATÍSTICAS DO NEW AUTHORS MODULE
    # ============================================
    new_authors_stats = {}
    if EmergingAuthor and AuthorBook and Chapter and admin_perms['can_view_new_authors']:
        new_authors_stats = {
            'total_authors': EmergingAuthor.objects.filter(is_active=True).count(),
            'total_books': AuthorBook.objects.filter(status='published').count(),
            'total_chapters': Chapter.objects.filter(is_published=True).count(),
        }

    # ============================================
    # ESTATÍSTICAS DO CHATBOT LITERÁRIO
    # ============================================
    chatbot_stats = {}
    recent_chat_sessions = []

    if ChatSession and ChatMessage and admin_perms['can_view_chat_session']:
        seven_days_ago = now - timedelta(days=7)
        chatbot_stats['total_sessions'] = ChatSession.objects.count()
        chatbot_stats['active_sessions'] = ChatSession.objects.filter(is_active=True).count()
        chatbot_stats['total_messages'] = ChatMessage.objects.count()
        chatbot_stats['recent_messages'] = ChatMessage.objects.filter(created_at__gte=seven_days_ago).count()
        chatbot_stats['corrected_messages'] = ChatMessage.objects.filter(has_correction=True).count()
        recent_chat_sessions = ChatSession.objects.select_related('user').order_by('-updated_at')[:5]

    if ChatbotKnowledge and admin_perms['can_view_chatbot_knowledge']:
        chatbot_stats['total_knowledge'] = ChatbotKnowledge.objects.count()
        chatbot_stats['active_knowledge'] = ChatbotKnowledge.objects.filter(is_active=True).count()
        chatbot_stats['top_knowledge'] = ChatbotKnowledge.objects.filter(
            is_active=True
        ).order_by('-times_used').first()
        chatbot_stats['total_kb_usage'] = ChatbotKnowledge.objects.aggregate(
            total=Sum('times_used')
        )['total'] or 0

    # ============================================
    # ESTATÍSTICAS DO NEWS (JORNAL LITERÁRIO)
    # ============================================
    news_stats = {}
    if Article and Quiz and admin_perms['can_view_news']:
        total_articles = Article.objects.count()
        published_articles = Article.objects.filter(is_published=True).count()
        breaking_news_count = Article.objects.filter(is_breaking=True, is_published=True).count()
        articles_by_type = Article.objects.values('content_type').annotate(
            count=Count('id')
        ).order_by('-count')
        total_quizzes = Quiz.objects.count()
        active_quizzes = Quiz.objects.filter(is_active=True).count()
        total_quiz_completions = Quiz.objects.aggregate(total=Sum('times_completed'))['total'] or 0
        total_subscribers = Newsletter.objects.filter(is_active=True).count() if Newsletter else 0
        total_views = Article.objects.aggregate(total=Sum('views_count'))['total'] or 0

        news_stats = {
            'total_articles': total_articles,
            'published_articles': published_articles,
            'breaking_news_count': breaking_news_count,
            'total_quizzes': total_quizzes,
            'active_quizzes': active_quizzes,
            'total_quiz_completions': total_quiz_completions,
            'total_subscribers': total_subscribers,
            'total_views': total_views,
            'articles_by_type': articles_by_type,
        }

    context = {
        **admin.site.each_context(request),
        'title': '',  # Removido para não mostrar texto 'Dashboard' extra
        'admin_perms': admin_perms,
        'stats': stats,
        'cover_stats': cover_stats,
        'books_by_category': books_by_category,
        'event_stats': event_stats,
        'recent_books': recent_books,
        'upcoming_events': upcoming_events,
        'avg_rating': avg_rating,
        'recent_books_count': recent_books_count,
        # Finance data
        'finance_stats': finance_stats,
        'campaign_stats': campaign_stats,
        'recent_subscriptions': recent_subscriptions,
        'active_campaigns': active_campaigns,
        'subscription_chart_data': subscription_chart_data,
        'user_registration_data': user_registration_data,
        'cancellation_data': cancellation_data,
        # New Authors data
        'new_authors_stats': new_authors_stats,
        # Chatbot data
        'chatbot_stats': chatbot_stats,
        'recent_chat_sessions': recent_chat_sessions,
        # News data
        'news_stats': news_stats,
    }

    return render(request, 'admin/dashboard.html', context)
