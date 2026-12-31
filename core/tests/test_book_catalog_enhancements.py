"""
Testes de regressão para melhorias no cadastro de livros, visibilidade de rascunhos,
séries/volumes, tradução/coautoria, avaliação com fonte, compra sem botão morto,
registro automático de proveniência de capa, revisão de análise de IA e limpeza de seções.
"""

from datetime import date
from decimal import Decimal
import importlib
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse

from core.admin.book_admin import BookAdmin, BookAdminForm
from core.models import Author, Banner, Book, Category, Event, Section, SectionItem, Serie
from core.models.image_rights import ImageRightsRecord
from core.services.image_rights_service import ImageRightsAuditService
from core.sitemaps import BookSitemap

User = get_user_model()


@override_settings(
    ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'],
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}},
)
class BookCatalogEnhancementsTest(TestCase):
    """Cobre os requisitos de catálogo, admin, proveniência e revisão de IA."""

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username='super_catalog',
            email='super_cat@test.local',
            password='password123',
        )

        # Simula perfil dbit_admin: apenas add/change/view dos modelos atuais do Core (sem delete, sem Serie)
        cls.dbit_user = User.objects.create_user(
            username='dbit_admin_sim',
            email='dbit_sim@test.local',
            password='password123',
            is_staff=True,
            is_superuser=False,
        )
        for model in (Book, Author, Category, Banner, Event, ImageRightsRecord):
            ct = ContentType.objects.get_for_model(model)
            for action in ('add', 'change', 'view'):
                perm = Permission.objects.get(
                    content_type=ct,
                    codename=f'{action}_{model._meta.model_name}',
                )
                cls.dbit_user.user_permissions.add(perm)

        cls.category = Category.objects.create(name='Ficção Científica', slug='ficcao-cientifica')
        cls.author = Author.objects.create(name='Pierce Brown', slug='pierce-brown')
        cls.coauthor = Author.objects.create(name='Autor Coautor', slug='autor-coautor')
        cls.serie = Serie.objects.create(name='Red Rising', slug='red-rising')

    def setUp(self):
        cache.clear()
        self.client = Client()
        rec_patcher = patch(
            'recommendations.services.BookRecommendationService.get_recommendations_for_book',
            return_value={'same_author': [], 'same_category': [], 'collaborative': []},
        )
        ai_rev_patcher = patch(
            'core.services.ai_review_service.AIReviewService.generate_review',
            return_value=None,
        )
        ai_exp_patcher = patch(
            'core.services.ai_review_service.AIReviewService.generate_expanded_analysis',
            return_value=None,
        )
        self._recs_mock = rec_patcher.start()
        self._ai_rev_mock = ai_rev_patcher.start()
        self._ai_exp_mock = ai_exp_patcher.start()
        self.addCleanup(rec_patcher.stop)
        self.addCleanup(ai_rev_patcher.stop)
        self.addCleanup(ai_exp_patcher.stop)

    def test_1_draft_book_hidden_from_public_and_visible_to_staff_preview(self):
        """Rascunhos ficam ocultos no site público, busca, home, autor e sitemap; staff pré-visualiza."""
        draft_book = Book.objects.create(
            title='Fúria Vermelha',
            slug='furia-vermelha',
            author=self.author,
            category=self.category,
            serie=self.serie,
            volume_serie=1,
            tradutor="Alexandre D'Elia",
            publication_date=date(2014, 1, 28),
            status_publicacao='draft',
        )

        section = Section.objects.create(
            title='Lançamentos',
            content_type='books',
            layout='carousel',
            active=True,
            order=0,
        )
        SectionItem.objects.create(
            section=section,
            content_type=ContentType.objects.get_for_model(Book),
            object_id=draft_book.id,
            order=0,
            active=True,
        )

        # Público anônimo não vê em nenhum ponto público
        self.assertEqual(
            self.client.get(reverse('core:book_detail', kwargs={'slug': draft_book.slug})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('core:book_detail_by_id', kwargs={'book_id': draft_book.id})).status_code,
            404,
        )
        self.assertNotContains(self.client.get(reverse('core:book_list')), 'Fúria Vermelha')
        self.assertNotContains(self.client.get(reverse('core:search') + '?q=Fúria'), 'Fúria Vermelha')
        self.assertNotContains(self.client.get(reverse('core:home')), 'Fúria Vermelha')
        self.assertNotContains(
            self.client.get(reverse('core:author_detail', kwargs={'slug': self.author.slug})),
            'Fúria Vermelha',
        )
        self.assertNotIn(draft_book, BookSitemap().items())

        # Equipe logada (staff restrito) consegue pré-visualizar
        self.client.force_login(self.dbit_user)
        preview_resp = self.client.get(reverse('core:book_detail', kwargs={'slug': draft_book.slug}))
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, 'Modo Pré-visualização (Rascunho)')
        self.assertContains(preview_resp, 'Red Rising — Volume 1')
        self.assertContains(preview_resp, "Alexandre D&#x27;Elia")

    def test_2_published_book_displays_series_volume_translator_coauthor_and_series_filter(self):
        """Livro publicado exibe série/volume, tradutor, coautor e funciona no filtro por série."""
        vol1 = Book.objects.create(
            title='Fúria Vermelha',
            slug='furia-vermelha-pub',
            author=self.author,
            category=self.category,
            serie=self.serie,
            volume_serie=1,
            ordem_serie=1,
            tradutor="Alexandre D'Elia",
            publication_date=date(2014, 1, 28),
            status_publicacao='published',
        )
        vol1.co_authors.add(self.coauthor)

        vol2 = Book.objects.create(
            title='Filho Dourado',
            slug='filho-dourado-pub',
            author=self.author,
            category=self.category,
            serie=self.serie,
            volume_serie=2,
            ordem_serie=2,
            publication_date=date(2015, 1, 6),
            status_publicacao='published',
        )

        resp = self.client.get(reverse('core:book_detail', kwargs={'slug': vol1.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Red Rising — Volume 1')
        self.assertContains(resp, 'Tradução:')
        self.assertContains(resp, "Alexandre D&#x27;Elia")
        self.assertContains(resp, 'Autor Coautor')
        self.assertContains(resp, 'Filho Dourado')

        list_resp = self.client.get(reverse('core:book_list') + f'?serie={self.serie.slug}')
        self.assertEqual(list_resp.status_code, 200)
        books_in_list = list(list_resp.context['books'])
        self.assertEqual(books_in_list, [vol1, vol2])

    def test_3_pending_cover_auto_creates_and_updates_provenance_without_duplicates(self):
        """Salvar livro com capa e licença pendente cria/atualiza ImageRightsRecord sem duplicar."""
        book = Book.objects.create(
            title='Livro Capa Pendente',
            slug='livro-capa-pendente',
            author=self.author,
            category=self.category,
            publication_date=date(2026, 1, 1),
            cover_license='pending',
            cover_source_url='https://www.amazon.com.br/dp/8535902775?tag=tmp',
            status_publicacao='draft',
        )
        dummy_cover = SimpleUploadedFile('capa_teste.png', b'PNG_FAKE_CONTENT_123456')
        book.cover_image.save('capa_teste.png', dummy_cover, save=False)

        admin_instance = BookAdmin(Book, None)
        req = RequestFactory().post('/admin/core/book/add/')
        req.user = self.dbit_user
        req.session = {}
        req._messages = FallbackStorage(req)

        form = BookAdminForm(instance=book)
        form.cleaned_data = {}
        form.changed_data = []

        # 1º save via Admin: cria exatamente 1 registro pendente
        admin_instance.save_model(req, book, form, change=False)

        ct = ContentType.objects.get_for_model(Book)
        records = ImageRightsRecord.objects.filter(
            content_type=ct,
            object_id=book.pk,
            image_field_name='cover_image',
        )
        self.assertEqual(records.count(), 1)
        record = records.first()
        self.assertEqual(record.audit_status, 'pending')
        self.assertEqual(record.source_url, 'https://www.amazon.com.br/dp/8535902775?tag=tmp')
        audit_status, _ = ImageRightsAuditService.get_field_audit_status(book, 'cover_image')
        self.assertNotEqual(audit_status, 'missing')

        # 2º save atualizando cover_source_url: atualiza sem duplicar e sem regularizar automaticamente
        book.cover_source_url = 'https://www.amazon.com.br/dp/8535902775'
        admin_instance.save_model(req, book, form, change=True)
        self.assertEqual(records.count(), 1)
        record.refresh_from_db()
        self.assertEqual(record.source_url, 'https://www.amazon.com.br/dp/8535902775')
        self.assertEqual(record.audit_status, 'pending')

    def test_4_rating_source_date_and_no_buy_button_without_partner_url(self):
        """Avaliação exibe nota/fonte/data; página sem link de compra não exibe botão morto."""
        book_no_link = Book.objects.create(
            title='Livro Sem Link',
            slug='livro-sem-link',
            author=self.author,
            category=self.category,
            publication_date=date(2025, 5, 1),
            average_rating=Decimal('4.80'),
            ratings_count=320,
            avaliacao_fonte='amazon',
            avaliacao_data=date(2026, 12, 1),
            price=Decimal('59.90'),
            preco_data_coleta=date(2026, 12, 2),
            purchase_partner_name='',
            purchase_partner_url='',
            status_publicacao='published',
        )
        resp = self.client.get(reverse('core:book_detail', kwargs={'slug': book_no_link.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '4,8')
        self.assertContains(resp, 'na Amazon')
        self.assertContains(resp, '01/12/2026')
        self.assertContains(resp, '02/12/2026')
        self.assertNotContains(resp, 'Lojas Indisponíveis')

        book_with_link = Book.objects.create(
            title='Livro Com Parceiro',
            slug='livro-com-parceiro',
            author=self.author,
            category=self.category,
            publication_date=date(2025, 5, 1),
            price=Decimal('49.90'),
            purchase_partner_name='Amazon',
            purchase_partner_url='https://www.amazon.com.br/dp/8535902775',
            status_publicacao='published',
        )
        resp_link = self.client.get(reverse('core:book_detail', kwargs={'slug': book_with_link.slug}))
        self.assertEqual(resp_link.status_code, 200)
        self.assertContains(resp_link, 'Comprar na Amazon')

    def test_5_ai_analysis_starts_pending_review_and_shows_only_after_approval(self):
        """Análise gerada por IA nasce pendente e só aparece ao público após aprovação no admin."""
        self._ai_rev_mock.return_value = {
            'resumo': 'Resumo gerado por IA aguardando revisão.',
            'perfil_leitor': 'Fãs de ficção científica.',
            'faixa_etaria': '14+',
            'complexidade': 'Média',
            'tempo_leitura': '10 horas',
            'temas_principais': ['Distopia'],
            'nota_geral': 9,
        }
        self._ai_exp_mock.return_value = {
            'contexto_historico': 'Contexto aguardando revisão humana.',
            'curiosidades': ['Curiosidade 1'],
            'personagens_principais': [{'nome': 'Darrow', 'papel': 'Protagonista'}],
        }

        book = Book.objects.create(
            title='Livro IA Pendente',
            slug='livro-ia-pendente',
            author=self.author,
            category=self.category,
            publication_date=date(2025, 6, 1),
            status_publicacao='published',
        )

        # Visitante anônimo dispara geração, mas não vê conteúdo pendente nem métricas de IA
        anon_resp = self.client.get(reverse('core:book_detail', kwargs={'slug': book.slug}))
        self.assertEqual(anon_resp.status_code, 200)
        book.refresh_from_db()
        self.assertEqual(book.ai_analysis_status, 'pending_review')
        self.assertIsNone(book.ai_reviewed_by)
        self.assertNotContains(anon_resp, 'Resumo gerado por IA aguardando revisão.')
        self.assertNotContains(anon_resp, 'Contexto aguardando revisão humana.')
        self.assertNotContains(anon_resp, 'Complexidade:')
        self.assertNotContains(anon_resp, 'Tempo de Leitura:')
        self.assertNotContains(anon_resp, 'Distopia')

        # Staff consegue pré-visualizar análise pendente com aviso e rótulo junto aos dados, sem cache público
        self.client.force_login(self.dbit_user)
        staff_resp = self.client.get(reverse('core:book_detail', kwargs={'slug': book.slug}))
        self.assertEqual(staff_resp.status_code, 200)
        self.assertEqual(staff_resp.headers.get('Cache-Control'), 'private, no-store, max-age=0')
        self.assertContains(staff_resp, 'Pré-visualização Equipe — Pendente de Revisão (oculto ao público)')
        self.assertContains(staff_resp, 'estimativa automática, pendente de revisão')
        self.assertContains(staff_resp, 'Estimativa automática, pendente de revisão')
        self.assertContains(staff_resp, 'Resumo gerado por IA aguardando revisão.')

        # Aprovação no admin libera para o público, registra revisor e data e remove rótulos de pendente
        self.client.post(
            reverse('admin:core_book_changelist'),
            {
                'action': 'aprovar_analise_ia',
                '_selected_action': [str(book.pk)],
            },
        )
        book.refresh_from_db()
        self.assertEqual(book.ai_analysis_status, 'approved')
        self.assertEqual(book.ai_reviewed_by, self.dbit_user)
        self.assertIsNotNone(book.ai_reviewed_at)

        self.client.logout()
        public_resp = self.client.get(reverse('core:book_detail', kwargs={'slug': book.slug}))
        self.assertEqual(public_resp.status_code, 200)
        self.assertContains(public_resp, 'Resumo gerado por IA aguardando revisão.')
        self.assertContains(public_resp, 'Contexto aguardando revisão humana.')
        self.assertContains(public_resp, 'Análise Inteligente da CG.BookStore')
        self.assertContains(public_resp, 'Distopia')
        self.assertNotContains(public_resp, 'estimativa automática, pendente de revisão')
        self.assertNotContains(public_resp, 'Estimativa automática, pendente de revisão')
        self.assertNotContains(public_resp, 'Pré-visualização Equipe')

    def test_6_legacy_english_sections_hidden_and_migrated_and_restricted_staff_works(self):
        """Seções legadas em inglês são ocultadas/migradas e usuário staff restrito usa o formulário."""
        pt_lanc = Section.objects.create(title='Lançamentos', content_type='books', active=True, order=0)
        pt_mais = Section.objects.create(title='Mais Vendidos', content_type='books', active=True, order=1)
        en_feat = Section.objects.create(title='Featured Books', content_type='books', active=True, order=2)
        en_new = Section.objects.create(title='New Releases', content_type='books', active=True, order=3)
        en_best = Section.objects.create(title='Bestsellers', content_type='books', active=True, order=4)

        legacy_book = Book.objects.create(
            title='Livro Em Seção Inglesa',
            slug='livro-secao-inglesa',
            author=self.author,
            category=self.category,
            publication_date=date(2024, 1, 1),
            status_publicacao='draft',
            ai_review={'resumo': 'Já existente'},
        )
        book_ct = ContentType.objects.get_for_model(Book)
        SectionItem.objects.create(section=en_new, content_type=book_ct, object_id=legacy_book.id, order=0)

        # Formulário já exclui os 3 títulos em inglês mesmo antes da migration de dados
        form_choices = list(BookAdminForm().fields['target_section'].queryset.values_list('title', flat=True))
        self.assertNotIn('Featured Books', form_choices)
        self.assertNotIn('New Releases', form_choices)
        self.assertNotIn('Bestsellers', form_choices)
        self.assertIn('Lançamentos', form_choices)
        self.assertIn('Mais Vendidos', form_choices)

        # Executa lógica da migration de dados 0077
        mig_mod = importlib.import_module(
            'core.migrations.0077_backfill_book_publication_ai_status_and_clean_sections'
        )
        mig_mod.backfill_books_and_clean_legacy_sections(apps, None)

        legacy_book.refresh_from_db()
        en_feat.refresh_from_db()
        en_new.refresh_from_db()
        en_best.refresh_from_db()
        self.assertEqual(legacy_book.status_publicacao, 'published')
        self.assertEqual(legacy_book.ai_analysis_status, 'approved')
        self.assertFalse(en_feat.active)
        self.assertFalse(en_new.active)
        self.assertFalse(en_best.active)
        self.assertTrue(
            SectionItem.objects.filter(
                section=pt_lanc,
                content_type=book_ct,
                object_id=legacy_book.id,
            ).exists()
        )
        self.assertIsNotNone(pt_mais.pk)

        # Staff restrito (dbit_admin_sim) acessa /admin/core/book/add/ e salva com os novos campos
        self.client.force_login(self.dbit_user)
        add_url = reverse('admin:core_book_add')
        add_get = self.client.get(add_url)
        self.assertEqual(add_get.status_code, 200)
        self.assertContains(add_get, 'status_publicacao')
        self.assertContains(add_get, 'tradutor')
        self.assertContains(add_get, 'avaliacao_fonte')
        self.assertContains(add_get, 'preco_data_coleta')
        self.assertContains(add_get, 'serie')

        post_resp = self.client.post(
            add_url,
            {
                'title': 'Livro Equipe Restrita',
                'slug': 'livro-equipe-restrita',
                'status_publicacao': 'draft',
                'author': str(self.author.pk),
                'category': str(self.category.pk),
                'serie': str(self.serie.pk),
                'volume_serie': '3',
                'tradutor': 'Tradutor Teste',
                'publication_date': '2026-05-01',
                'language': 'pt',
                'cover_license': 'pending',
                'ai_analysis_status': 'not_generated',
                'core-imagerightsrecord-content_type-object_id-TOTAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-INITIAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MIN_NUM_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MAX_NUM_FORMS': '1000',
                'Video_related_books-TOTAL_FORMS': '0',
                'Video_related_books-INITIAL_FORMS': '0',
                'Video_related_books-MIN_NUM_FORMS': '0',
                'Video_related_books-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        created = Book.objects.get(slug='livro-equipe-restrita')
        self.assertEqual(created.status_publicacao, 'draft')
        self.assertEqual(created.serie, self.serie)
        self.assertEqual(created.volume_serie, 3)
        self.assertEqual(created.tradutor, 'Tradutor Teste')

        # Staff restrito continua sem delete e sem acesso a outros módulos
        self.assertEqual(
            self.client.get(reverse('admin:core_book_delete', args=[created.pk])).status_code,
            403,
        )
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 403)

    def test_7_furia_vermelha_without_serie_and_legacy_minimal_book_render_200(self):
        """Livro com volume sem série e livro legado mínimo renderizam 200 sem TemplateSyntaxError."""
        furia = Book.objects.create(
            title='Fúria Vermelha',
            slug='furia-vermelha-524',
            author=self.author,
            category=self.category,
            serie=None,
            volume_serie=1,
            tradutor="Alexandre D'Elia",
            isbn='9788525058225',
            publication_date=date(2014, 1, 28),
            purchase_partner_name='Amazon',
            purchase_partner_url='https://www.amazon.com.br/dp/8525058226?tag=cgbookstore-20',
            available_print=True,
            available_kindle=True,
            google_books_id='gb_furia_524',
            preview_link='https://books.google.com/preview',
            info_link='https://books.google.com/info',
            status_publicacao='published',
        )
        resp = self.client.get(reverse('core:book_detail', kwargs={'slug': furia.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Volume 1')
        self.assertContains(resp, "Alexandre D&#x27;Elia")
        self.assertContains(resp, '9788525058225')
        self.assertContains(resp, 'Comprar na Amazon')
        self.assertContains(resp, furia.affiliate_url)
        self.assertContains(resp, 'Livro Físico')
        self.assertContains(resp, 'Kindle')

        # Livro antigo sem campos opcionais continua abrindo normalmente
        legacy_minimal = Book.objects.create(
            title='Livro Antigo Mínimo',
            slug='livro-antigo-minimo',
            publication_date=date(1990, 1, 1),
            status_publicacao='published',
        )
        resp_legacy = self.client.get(reverse('core:book_detail', kwargs={'slug': legacy_minimal.slug}))
        self.assertEqual(resp_legacy.status_code, 200)
        self.assertNotContains(resp_legacy, 'Lojas Indisponíveis')

    def test_8_migration_0078_reverts_unreviewed_ai_and_grants_serie_perms_to_restricted_staff(self):
        """Migration 0078 reverte IA sem revisor para pending_review e libera Serie (add/change/view) para staff restrito."""
        unreviewed_book = Book.objects.create(
            title='Livro IA Sem Revisor',
            slug='livro-ia-sem-revisor',
            author=self.author,
            category=self.category,
            publication_date=date(2020, 1, 1),
            status_publicacao='published',
            ai_review={'resumo': 'Gerado antes da revisão'},
            ai_analysis_status='approved',
            ai_reviewed_by=None,
        )
        reviewed_book = Book.objects.create(
            title='Livro IA Já Revisado',
            slug='livro-ia-ja-revisado',
            author=self.author,
            category=self.category,
            publication_date=date(2020, 1, 1),
            status_publicacao='published',
            ai_review={'resumo': 'Revisado por humano'},
            ai_analysis_status='approved',
            ai_reviewed_by=self.superuser,
        )

        # Garantir estado inicial sem permissões de Série no usuário restrito
        self.dbit_user.user_permissions.filter(content_type__model='serie').delete()

        mig_0078 = importlib.import_module(
            'core.migrations.0078_fix_unreviewed_ai_status_and_grant_serie_perms'
        )
        mig_0078.fix_unreviewed_ai_and_grant_serie_perms(apps, None)

        unreviewed_book.refresh_from_db()
        reviewed_book.refresh_from_db()
        self.assertEqual(unreviewed_book.ai_analysis_status, 'pending_review')
        self.assertEqual(reviewed_book.ai_analysis_status, 'approved')

        # Recarregar usuário para limpar cache de permissões
        refreshed_staff = User.objects.get(pk=self.dbit_user.pk)
        self.assertTrue(refreshed_staff.has_perm('core.add_serie'))
        self.assertTrue(refreshed_staff.has_perm('core.change_serie'))
        self.assertTrue(refreshed_staff.has_perm('core.view_serie'))
        self.assertFalse(refreshed_staff.has_perm('core.delete_serie'))

        # Staff restrito cria nova série via admin de Serie e vincula via formulário de Livro
        self.client.force_login(refreshed_staff)
        serie_add_resp = self.client.post(
            reverse('admin:core_serie_add'),
            {'name': 'Trilogia da Fúria', 'slug': 'trilogia-da-furia', 'description': ''},
        )
        self.assertEqual(serie_add_resp.status_code, 302)
        created_serie = Serie.objects.get(slug='trilogia-da-furia')
        self.assertEqual(
            self.client.get(reverse('admin:core_serie_delete', args=[created_serie.pk])).status_code,
            403,
        )

        # Também funciona criando série inline pelo campo new_serie_name no BookAdmin
        post_book_resp = self.client.post(
            reverse('admin:core_book_add'),
            {
                'title': 'Livro Com Nova Série Inline',
                'slug': 'livro-nova-serie-inline',
                'status_publicacao': 'published',
                'author': str(self.author.pk),
                'category': str(self.category.pk),
                'new_serie_name': 'Série Inline Nova',
                'volume_serie': '1',
                'publication_date': '2026-06-01',
                'language': 'pt',
                'cover_license': 'pending',
                'ai_analysis_status': 'not_generated',
                'core-imagerightsrecord-content_type-object_id-TOTAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-INITIAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MIN_NUM_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MAX_NUM_FORMS': '1000',
                'Video_related_books-TOTAL_FORMS': '0',
                'Video_related_books-INITIAL_FORMS': '0',
                'Video_related_books-MIN_NUM_FORMS': '0',
                'Video_related_books-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(post_book_resp.status_code, 302)
        created_inline_book = Book.objects.get(slug='livro-nova-serie-inline')
        self.assertIsNotNone(created_inline_book.serie)
        self.assertEqual(created_inline_book.serie.name, 'Série Inline Nova')
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 403)

    def test_9_migration_0079_restricts_dbit_admin_and_resets_id_524_and_unreviewed_ai(self):
        """Migration 0079 remove grupos/permissões amplas do dbit_admin e reverte IA do ID 524 para pending_review."""
        from django.contrib.auth.models import Group
        from django.utils import timezone

        dbit_real = User.objects.create_user(
            username='dbit_admin',
            email='dbit_real@test.local',
            password='password123',
            is_staff=True,
            is_superuser=False,
        )
        broad_group = Group.objects.create(name='Prime')
        broad_group.permissions.set(Permission.objects.all()[:20])
        dbit_real.groups.add(broad_group)

        # Conceder permissões extras indevidas diretas (news, partners, product_analytics, auth, finance, video, weeklychronicle, delete)
        for perm in Permission.objects.filter(
            codename__in=[
                'view_user', 'view_subscription', 'view_article', 'view_affiliatepartner',
                'view_video', 'view_weeklychronicle', 'delete_book', 'view_site',
            ]
        ):
            dbit_real.user_permissions.add(perm)

        book_524 = Book.objects.create(
            id=524,
            title='Fúria Vermelha (ID 524)',
            slug='furia-vermelha-id-524',
            author=self.author,
            category=self.category,
            publication_date=date(2014, 1, 28),
            status_publicacao='published',
            ai_review={
                'resumo': 'Resumo IA não revisado.',
                'perfil_leitor': 'Leitores de sci-fi',
                'faixa_etaria': '16+',
                'complexidade': 'Alta',
                'tempo_leitura': '12 horas',
                'temas_principais': ['Revolução'],
                'nota_geral': 9,
            },
            ai_analysis_status='approved',
            ai_reviewed_by=dbit_real,
            ai_reviewed_at=timezone.now(),
        )

        mig_0079 = importlib.import_module(
            'core.migrations.0079_restrict_dbit_admin_scope_and_reset_unreviewed_ai'
        )
        mig_0079.restrict_dbit_admin_and_reset_unreviewed_ai(apps, None)

        dbit_refreshed = User.objects.get(pk=dbit_real.pk)
        self.assertEqual(dbit_refreshed.groups.count(), 0)
        self.assertFalse(dbit_refreshed.has_perm('core.delete_book'))
        self.assertFalse(dbit_refreshed.has_perm('core.view_video'))
        self.assertFalse(dbit_refreshed.has_perm('core.view_weeklychronicle'))
        self.assertFalse(dbit_refreshed.has_perm('auth.view_user'))
        self.assertFalse(dbit_refreshed.has_perm('finance.view_subscription'))
        self.assertFalse(dbit_refreshed.has_perm('news.view_article'))

        book_524.refresh_from_db()
        self.assertEqual(book_524.ai_analysis_status, 'pending_review')
        self.assertIsNone(book_524.ai_reviewed_by)
        self.assertIsNone(book_524.ai_reviewed_at)

        # Público não vê dados de IA (faixa etária/complexidade/tempo de leitura/resumo) enquanto pendente
        anon_resp = self.client.get(reverse('core:book_detail', kwargs={'slug': book_524.slug}))
        self.assertEqual(anon_resp.status_code, 200)
        self.assertNotContains(anon_resp, 'Resumo IA não revisado.')
        self.assertNotContains(anon_resp, 'Complexidade:')
        self.assertNotContains(anon_resp, 'Tempo de Leitura:')

        # Painel /admin/ como dbit_admin exibe apenas Core e bloqueia rotas restritas e delete
        self.client.force_login(dbit_refreshed)
        admin_index = self.client.get(reverse('admin:index'))
        self.assertEqual(admin_index.status_code, 200)
        self.assertContains(admin_index, '/admin/core/book/')
        self.assertContains(admin_index, '/admin/core/serie/')
        self.assertNotContains(admin_index, '/admin/news/')
        self.assertNotContains(admin_index, '/admin/partners/')
        self.assertNotContains(admin_index, '/admin/socialaccount/')
        self.assertNotContains(admin_index, '/admin/core/video/')
        self.assertNotContains(admin_index, '/admin/core/weeklychronicle/')

        book_list_admin = self.client.get(reverse('admin:core_book_changelist'))
        self.assertEqual(book_list_admin.status_code, 200)
        self.assertNotContains(book_list_admin, 'delete_selected')
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 403)
        self.assertEqual(self.client.get('/admin/finance/subscription/').status_code, 403)

    def test_10_saving_book_in_admin_never_auto_approves_or_stamps_ai_review(self):
        """Editar e salvar livro no Admin sem ação explícita nunca aprova IA nem preenche Revisado Por."""
        book = Book.objects.create(
            title='Fúria Vermelha Sem Carimbo',
            slug='furia-vermelha-sem-carimbo',
            author=self.author,
            category=self.category,
            publication_date=date(2014, 1, 28),
            status_publicacao='published',
            ai_review={'resumo': 'Análise aguardando revisão humana.'},
            ai_analysis_status='pending_review',
        )

        self.client.force_login(self.dbit_user)
        change_url = reverse('admin:core_book_change', args=[book.pk])
        post_resp = self.client.post(
            change_url,
            {
                'title': 'Fúria Vermelha Sem Carimbo',
                'slug': 'furia-vermelha-sem-carimbo',
                'status_publicacao': 'published',
                'author': str(self.author.pk),
                'category': str(self.category.pk),
                'volume_serie': '1',
                'tradutor': "Alexandre D'Elia",
                'publication_date': '2014-01-28',
                'language': 'pt',
                'cover_license': 'pending',
                'ai_review': '{"resumo": "Análise aguardando revisão humana."}',
                'core-imagerightsrecord-content_type-object_id-TOTAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-INITIAL_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MIN_NUM_FORMS': '0',
                'core-imagerightsrecord-content_type-object_id-MAX_NUM_FORMS': '1000',
                'Video_related_books-TOTAL_FORMS': '0',
                'Video_related_books-INITIAL_FORMS': '0',
                'Video_related_books-MIN_NUM_FORMS': '0',
                'Video_related_books-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        book.refresh_from_db()
        self.assertEqual(book.tradutor, "Alexandre D'Elia")
        self.assertEqual(book.ai_analysis_status, 'pending_review')
        self.assertIsNone(book.ai_reviewed_by)
        self.assertIsNone(book.ai_reviewed_at)

        # Somente ação explícita aprova e registra revisor/data
        self.client.post(
            reverse('admin:core_book_changelist'),
            {
                'action': 'aprovar_analise_ia',
                '_selected_action': [str(book.pk)],
            },
        )
        book.refresh_from_db()
        self.assertEqual(book.ai_analysis_status, 'approved')
        self.assertEqual(book.ai_reviewed_by, self.dbit_user)
        self.assertIsNotNone(book.ai_reviewed_at)
