"""
Testes de regressão para permissões do Django Admin e dashboard customizada.
Garante que usuários staff não-superusuários vejam e executem apenas
o que suas permissões explícitas permitem, protegendo contra acesso indevido
a outros módulos, dados de terceiros e ações destrutivas.
"""

from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import Author, Banner, Book, Category, Event
from core.models.image_rights import ImageRightsRecord

User = get_user_model()


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'])
class AdminPermissionsRegressionTest(TestCase):
    """Testa restrição estrita de permissões no painel administrativo."""

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username='super_admin_perm',
            email='super@test.local',
            password='password123',
        )

        # Usuário staff restrito: apenas add/change/view em Book e Author
        cls.staff_book_author = User.objects.create_user(
            username='staff_book_author',
            email='staff_ba@test.local',
            password='password123',
            is_staff=True,
            is_superuser=False,
        )
        for model in (Book, Author):
            ct = ContentType.objects.get_for_model(model)
            for action in ('add', 'change', 'view'):
                perm = Permission.objects.get(
                    content_type=ct,
                    codename=f'{action}_{model._meta.model_name}',
                )
                cls.staff_book_author.user_permissions.add(perm)

        # Usuário staff somente leitura (add + view, SEM change e SEM delete)
        cls.staff_view_only = User.objects.create_user(
            username='staff_view_only',
            email='staff_vo@test.local',
            password='password123',
            is_staff=True,
            is_superuser=False,
        )
        for model in (Book, Author, Banner, Event, ImageRightsRecord):
            ct = ContentType.objects.get_for_model(model)
            for action in ('add', 'view'):
                perm = Permission.objects.get(
                    content_type=ct,
                    codename=f'{action}_{model._meta.model_name}',
                )
                cls.staff_view_only.user_permissions.add(perm)

        # Usuário staff somente visualização em Author (sem Book)
        cls.staff_author_only = User.objects.create_user(
            username='staff_author_only',
            email='staff_ao@test.local',
            password='password123',
            is_staff=True,
            is_superuser=False,
        )
        author_ct = ContentType.objects.get_for_model(Author)
        cls.staff_author_only.user_permissions.add(
            Permission.objects.get(content_type=author_ct, codename='view_author')
        )

        # Usuário comum sem is_staff
        cls.regular_user = User.objects.create_user(
            username='regular_reader',
            email='reader@test.local',
            password='password123',
            is_staff=False,
            is_superuser=False,
        )

        cls.category = Category.objects.create(name='Fantasia Perm', slug='fantasia-perm')
        cls.author = Author.objects.create(name='Autor Perm', slug='autor-perm')
        cls.book = Book.objects.create(
            title='Livro Perm',
            slug='livro-perm',
            author=cls.author,
            category=cls.category,
            publication_date='2025-01-01',
        )
        cls.banner = Banner.objects.create(title='Banner Perm')
        now = timezone.now()
        cls.event = Event.objects.create(
            title='Evento Perm',
            slug='evento-perm',
            description='Desc',
            banner_image='events/banners/test.jpg',
            start_date=now + timedelta(days=1),
            end_date=now + timedelta(days=2),
        )

    def test_1_and_2_restricted_staff_sees_only_books_and_authors_on_dashboard(self):
        """
        Usuário staff com add/change/view apenas de Livro e Autor
        vê somente Core (Livros e Autores) e não vê blocos sensíveis ou outros apps.
        """
        client = Client()
        client.force_login(self.staff_book_author)

        resp = client.get('/admin/')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')

        # Deve ver Livros e Autores
        self.assertIn('/admin/core/book/', html)
        self.assertIn('/admin/core/author/', html)

        # NÃO deve ver apps/modelos não autorizados nem blocos de terceiros
        forbidden_snippets = [
            '/admin/auth/user/',
            '/admin/auth/group/',
            '/admin/finance/',
            '/admin/accounts/',
            '/admin/chatbot_literario/',
            '/admin/debates/',
            '/admin/recommendations/',
            '/admin/news/',
            '/admin/new_authors/',
            '/admin/core/video/',
            '/admin/core/section/',
            '/admin/core/imagerightsrecord/',
            '/admin/audit/image-copyright/',
            '/admin/product-analytics/',
            'Últimas Assinaturas',
            'Conversas Recentes',
            'Base de Conhecimento',
            'Campanhas Ativas',
        ]
        for snippet in forbidden_snippets:
            self.assertNotIn(snippet, html, f'Dashboard vazou "{snippet}" para usuário restrito')

        # get_app_list retorna apenas Core com Book e Author
        rf = RequestFactory()
        req = rf.get('/admin/')
        req.user = self.staff_book_author
        app_list = admin.site.get_app_list(req)
        self.assertEqual([a['app_label'] for a in app_list], ['core'])
        self.assertEqual(
            sorted(m['object_name'] for m in app_list[0]['models']),
            ['Author', 'Book'],
        )

    def test_3_no_delete_selected_and_direct_delete_returns_403(self):
        """
        Usuário sem permissão de delete não vê 'Remover selecionados'
        e tentativa direta (GET/POST delete ou POST bulk delete_selected) retorna 403.
        """
        client = Client()
        client.force_login(self.staff_book_author)

        for changelist_url in ('/admin/core/book/', '/admin/core/author/'):
            resp = client.get(changelist_url)
            self.assertEqual(resp.status_code, 200)
            self.assertNotIn('delete_selected', resp.content.decode('utf-8'))

        # Tentativa direta de exclusão individual -> 403
        delete_url = reverse('admin:core_book_delete', args=[self.book.pk])
        self.assertEqual(client.get(delete_url).status_code, 403)
        self.assertEqual(client.post(delete_url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

        # Tentativa de action delete_selected via POST -> não exclui (403 ou ignorado sem remoção)
        client.post(
            reverse('admin:core_book_changelist'),
            {
                'action': 'delete_selected',
                '_selected_action': [str(self.book.pk)],
                'post': 'yes',
            },
        )
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_3b_view_only_staff_cannot_see_or_run_mutating_actions_or_tools(self):
        """
        Usuário sem permissão 'change' ou 'delete' não vê ações mutantes
        nem acessa views administrativas restritas (Google Books, AI, delete-author-works, etc.).
        """
        client = Client()
        client.force_login(self.staff_view_only)

        # Changelists renderizam (inclusive BannerAdmin sem erro de format_html)
        for url in (
            '/admin/core/book/',
            '/admin/core/author/',
            '/admin/core/banner/',
            '/admin/core/event/',
            '/admin/core/imagerightsrecord/',
        ):
            resp = client.get(url)
            self.assertEqual(resp.status_code, 200, f'Falha ao carregar {url}')
            html = resp.content.decode('utf-8')
            self.assertNotIn('delete_selected', html)
            self.assertNotIn('marcar_como_autorizada_editora', html)
            self.assertNotIn('activate_banners', html)
            self.assertNotIn('mark_as_featured', html)
            self.assertNotIn('action_suspend_public_display', html)

        # Tentativa direta de POST em action de Book -> não altera
        client.post(
            reverse('admin:core_book_changelist'),
            {
                'action': 'marcar_como_autorizada_editora',
                '_selected_action': [str(self.book.pk)],
            },
        )
        self.book.refresh_from_db()
        self.assertNotEqual(self.book.cover_license, 'publisher_authorized')

        # BookInline.has_delete_permission exige core.change_book e core.change_author
        rf = RequestFactory()
        req = rf.get('/admin/core/author/')
        req.user = self.staff_view_only
        from core.admin.author_admin import BookInline
        inline = BookInline(Author, admin.site)
        self.assertFalse(inline.has_delete_permission(req, self.author))

        # Views customizadas protegidas retornam 403 quando falta permissão
        self.assertEqual(
            client.post(reverse('admin_tools:delete_author_works', args=[self.author.pk])).status_code,
            403,
        )
        self.assertEqual(
            client.post(
                reverse('admin_tools:associate_book'),
                data='{"book_id": 1, "author_id": 1}',
                content_type='application/json',
            ).status_code,
            403,
        )
        self.assertEqual(client.get(reverse('copyright_batch_review_groups')).status_code, 403)
        self.assertEqual(client.get(reverse('copyright_audit_dashboard')).status_code, 403)
        self.assertEqual(client.get(reverse('copyright_audit_queue')).status_code, 403)
        self.assertEqual(client.get(reverse('copyright_compliance_map')).status_code, 403)
        self.assertEqual(client.get(reverse('admin_tools:reports_dashboard')).status_code, 403)
        self.assertEqual(client.get(reverse('admin:google_books_search')).status_code, 403)

        # Os botões desses recursos não devem aparecer no dashboard nem no nav-global
        dash_html = client.get('/admin/').content.decode('utf-8')
        for hidden_url in (
            reverse('copyright_compliance_map'),
            reverse('copyright_audit_queue'),
            reverse('copyright_audit_dashboard'),
            reverse('admin_tools:reports_dashboard'),
            reverse('admin:google_books_search'),
        ):
            self.assertNotIn(hidden_url, dash_html, f'Botão oculto vazou no dashboard: {hidden_url}')

        self.assertEqual(
            client.post(reverse('copyright_batch_review_apply', args=['any'])).status_code,
            403,
        )
        self.assertEqual(client.get(reverse('admin_tools:health_check')).status_code, 403)
        self.assertEqual(client.get(reverse('admin_tools:export_finance_markdown')).status_code, 403)

    def test_4_direct_access_to_forbidden_models_and_views_returns_403(self):
        """
        Acesso direto a listagens e views customizadas sem permissão retorna 403
        (ou 404 para app_index não autorizado), nunca exibindo dados.
        """
        client = Client()
        client.force_login(self.staff_book_author)

        forbidden_403_urls = [
            '/admin/auth/user/',
            '/admin/auth/group/',
            '/admin/finance/subscription/',
            '/admin/finance/order/',
            '/admin/accounts/userprofile/',
            '/admin/accounts/accountdeletion/',
            '/admin/accounts/accountdeletion/dashboard/',
            '/admin/chatbot_literario/chatsession/',
            '/admin/debates/debatetopic/',
            '/admin/recommendations/recommendation/',
            '/admin/core/video/',
            '/admin/core/section/',
            '/admin/core/imagerightsrecord/',
            '/admin/audit/image-copyright/',
            '/admin/audit/image-copyright/queue/',
            '/admin/audit/image-copyright/compliance-map/',
            '/admin/audit/image-copyright/batch/',
            '/admin/product-analytics/',
            reverse('admin_tools:reports_dashboard'),
            reverse('admin_tools:export_finance_markdown'),
            reverse('admin_tools:export_videos_csv'),
            reverse('admin_tools:health_check'),
            reverse('admin_tools:setup_initial_data'),
            reverse('admin_tools:redis_test'),
            reverse('admin:google_books_search'),
        ]
        for url in forbidden_403_urls:
            resp = client.get(url)
            self.assertEqual(resp.status_code, 403, f'Esperado 403 em {url}, veio {resp.status_code}')

        # Usuário sem core.add_book não acessa Google Books nem IA de livros
        author_client = Client()
        author_client.force_login(self.staff_author_only)
        self.assertEqual(author_client.get(reverse('admin:google_books_search')).status_code, 403)
        self.assertEqual(author_client.post(reverse('admin:google_books_import', args=['fake123'])).status_code, 403)
        self.assertEqual(author_client.post(reverse('core:admin_book_analyze_metadata')).status_code, 403)
        self.assertEqual(author_client.post(reverse('core:admin_book_create_author_quick')).status_code, 403)
        self.assertEqual(author_client.post(reverse('core:admin_book_create_category_quick')).status_code, 403)

        # app_index sem permissão no app retorna 404 no Django Admin
        for app_url in ('/admin/auth/', '/admin/finance/', '/admin/news/', '/admin/new_authors/'):
            self.assertEqual(client.get(app_url).status_code, 404, f'Esperado 404 em {app_url}')

    def test_5_superuser_continues_seeing_everything(self):
        """Superusuário continua vendo todos os módulos, blocos e ações normalmente."""
        client = Client()
        client.force_login(self.superuser)

        resp = client.get('/admin/')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        for expected in (
            '/admin/auth/',
            '/admin/finance/',
            '/admin/accounts/',
            '/admin/chatbot_literario/',
            '/admin/news/',
            '/admin/new_authors/',
            'Últimas Assinaturas',
            'Conversas Recentes',
            '/admin/product-analytics/',
        ):
            self.assertIn(expected, html, f'Superusuário não viu {expected}')

        # Superuser vê delete_selected em BookAdmin
        book_resp = client.get('/admin/core/book/')
        self.assertEqual(book_resp.status_code, 200)
        self.assertIn('delete_selected', book_resp.content.decode('utf-8'))

        # Superuser acessa views protegidas
        self.assertEqual(client.get(reverse('admin:auth_user_changelist')).status_code, 200)
        self.assertEqual(client.get(reverse('product_analytics:dashboard')).status_code, 200)
        self.assertEqual(client.get(reverse('copyright_audit_dashboard')).status_code, 200)

    def test_6_regular_and_anonymous_users_cannot_access_admin(self):
        """Usuário comum (sem is_staff) e anônimo são redirecionados para login."""
        anon = Client()
        self.assertEqual(anon.get('/admin/').status_code, 302)
        self.assertEqual(anon.get('/admin/core/book/').status_code, 302)

        reg = Client()
        reg.force_login(self.regular_user)
        resp = reg.get('/admin/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('login', resp.url)
        self.assertEqual(reg.get('/admin/core/book/').status_code, 302)
