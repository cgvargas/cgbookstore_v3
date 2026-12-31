import importlib
import os
from datetime import date

from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Badge, MonthlyRanking, UserBadge
from core.admin.banner_admin import BannerAdmin
from core.admin.literary_universe_admin import UniverseBannerAdmin
from core.models import Banner
from core.models.literary_universe import UniverseBanner

User = get_user_model()


class RemainingFixesTestCase(TestCase):
    """Testes das correções restantes: cookies, ranking 0 XP, redirect 301, avatares e BannerAdmin."""

    def test_legacy_minha_biblioteca_redirects_301_to_biblioteca(self):
        response = self.client.get('/accounts/minha-biblioteca/', follow=False)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], '/biblioteca/')

        response_qs = self.client.get('/accounts/minha-biblioteca/?shelf=reading', follow=False)
        self.assertEqual(response_qs.status_code, 301)
        self.assertEqual(response_qs['Location'], '/biblioteca/?shelf=reading')

    def test_cookie_consent_persists_in_cookie_and_localstorage(self):
        js_path = os.path.join(settings.BASE_DIR, 'static', 'js', 'cookie-consent.js')
        with open(js_path, encoding='utf-8') as f:
            js_source = f.read()

        self.assertIn('CONSENT_STORAGE_KEY', js_source)
        self.assertIn('localStorage.setItem', js_source)
        self.assertIn('localStorage.getItem', js_source)
        self.assertIn('acceptEssential', js_source)
        self.assertIn('hideBanner()', js_source)

        base_path = os.path.join(settings.BASE_DIR, 'templates', 'base.html')
        with open(base_path, encoding='utf-8') as f:
            base_html = f.read()
        self.assertIn('js/cookie-consent.js', base_html)

    def test_zero_xp_user_not_ranked_and_does_not_receive_top_10_badge(self):
        top10_badge, _ = Badge.objects.get_or_create(
            slug='top-10-do-mes',
            defaults={
                'name': 'Top 10 do Mês',
                'description': 'Fique entre os 10 melhores leitores do mês',
                'icon': '👑',
                'rarity': 'platinum',
                'category': 'achievement',
                'requirements_json': {'ranking_position': 10},
            },
        )
        zero_user = User.objects.create_user(
            username='conta_zerada_xp',
            email='zero@example.com',
            password='StrongPassword!2026',
        )
        self.client.force_login(zero_user)

        dash_resp = self.client.get(reverse('core:gamification_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertIsNone(dash_resp.context['ranking_position'])
        self.assertFalse(dash_resp.context['top_5_ranking'].exists())
        self.assertContains(dash_resp, '--')
        self.assertContains(dash_resp, 'Ranking Mensal')
        self.assertContains(dash_resp, 'Ranking ainda não disponível para este mês.')

        rank_resp = self.client.get(reverse('core:monthly_ranking'))
        self.assertEqual(rank_resp.status_code, 200)
        self.assertIsNone(rank_resp.context['user_position'])
        self.assertEqual(rank_resp.context['total_participants'], 0)
        self.assertFalse(rank_resp.context['rankings'].exists())

        api_rank_resp = self.client.get(reverse('core:api_monthly_ranking'))
        self.assertEqual(api_rank_resp.status_code, 200)
        api_data = api_rank_resp.json()
        self.assertIsNone(api_data['user_position'])
        self.assertEqual(api_data['total_participants'], 0)
        self.assertEqual(api_data['ranking'], [])

        today = date.today()
        ranking = MonthlyRanking.objects.get(user=zero_user, month=today.month, year=today.year)
        self.assertEqual(ranking.rank_position, 0)

        awarded = UserBadge.check_and_award_badges(zero_user)
        self.assertFalse(UserBadge.objects.filter(user=zero_user, badge=top10_badge).exists())
        self.assertEqual(awarded, [])

        # Usuário com XP positivo entra em #1 e pode receber o selo; conta zerada segue #0
        active_user = User.objects.create_user(
            username='leitor_ativo_xp',
            email='ativo@example.com',
            password='StrongPassword!2026',
        )
        active_rank = MonthlyRanking.objects.create(
            user=active_user,
            month=today.month,
            year=today.year,
            total_xp=50,
            books_read=1,
            pages_read=200,
            total_score=350,
        )
        MonthlyRanking.recalculate_positions(today.month, today.year)
        active_rank.refresh_from_db()
        ranking.refresh_from_db()
        self.assertEqual(active_rank.rank_position, 1)
        self.assertEqual(ranking.rank_position, 0)
        self.assertTrue(top10_badge.check_requirements(active_user))
        self.assertFalse(top10_badge.check_requirements(zero_user))

    def test_migration_0022_cleans_bogus_zero_xp_rankings_and_top10_badges(self):
        top10_badge, _ = Badge.objects.get_or_create(
            slug='top-10-do-mes',
            defaults={
                'name': 'Top 10 do Mês',
                'description': 'Top 10',
                'icon': '👑',
                'rarity': 'platinum',
                'category': 'achievement',
                'requirements_json': {'ranking_position': 10},
            },
        )
        zero_user = User.objects.create_user(
            username='migr_zero_xp',
            email='migrzero@example.com',
            password='StrongPassword!2026',
        )
        today = date.today()
        bogus_rank = MonthlyRanking.objects.create(
            user=zero_user,
            month=today.month,
            year=today.year,
            total_xp=0,
            total_score=0,
            rank_position=1,
        )
        UserBadge.objects.create(user=zero_user, badge=top10_badge)

        mig = importlib.import_module('accounts.migrations.0022_reset_zero_xp_monthly_rankings_and_top10_badges')
        from django.apps import apps
        mig.cleanup_zero_xp_rankings_and_top10_badges(apps, None)

        bogus_rank.refresh_from_db()
        self.assertEqual(bogus_rank.rank_position, 0)
        self.assertFalse(UserBadge.objects.filter(user=zero_user, badge=top10_badge).exists())

    def test_banner_admin_thumbnails_show_image_or_placeholder(self):
        admin_site = AdminSite()
        banner_admin = BannerAdmin(Banner, admin_site)
        empty_banner = Banner(title='Banner Sem Midia')
        placeholder_html = banner_admin.image_preview(empty_banner)
        self.assertIn('Sem imagem', placeholder_html)

        img_banner = Banner(title='Banner Com Imagem')
        img_banner.image.name = 'banners/home/teste_banner.png'
        img_html = banner_admin.image_preview(img_banner)
        self.assertIn('<img ', img_html)
        self.assertIn('object-fit: cover', img_html)
        self.assertIn('Indisponível', img_html)

        ub_admin = UniverseBannerAdmin(UniverseBanner, admin_site)
        empty_ub = UniverseBanner(title='UB Vazio')
        self.assertIn('Sem imagem', ub_admin.banner_preview(empty_ub))

    def test_public_avatars_preserve_square_aspect_ratio(self):
        css_path = os.path.join(settings.BASE_DIR, 'static', 'css', 'library-profile.css')
        with open(css_path, encoding='utf-8') as f:
            css_text = f.read()
        self.assertIn('aspect-ratio: 1 / 1;', css_text)
        self.assertIn('flex-shrink: 0;', css_text)

        author_profile_path = os.path.join(
            settings.BASE_DIR, 'new_authors', 'templates', 'new_authors', 'author_profile.html'
        )
        with open(author_profile_path, encoding='utf-8') as f:
            ap_html = f.read()
        self.assertIn('aspect-ratio: 1 / 1;', ap_html)
        self.assertIn('object-fit: cover;', ap_html)
