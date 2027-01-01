from datetime import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from news.models import Article, ArticleComment, Category, Quiz
from news.services.gemini_service import GeminiNewsService
from news.services.rss_aggregator import RSSAggregator
from news.services.text_sanitizer import (
    fix_inline_tag_spacing,
    normalize_article_figures,
    sanitize_imported_news_html,
    strip_raw_citations,
)

User = get_user_model()


class NewsTextSanitizerTestCase(TestCase):
    """Testes unitários de espaçamento em itálicos e remoção de citações cruas na importação."""

    def test_fix_inline_tag_spacing_fixes_glued_words_without_breaking_punctuation(self):
        self.assertEqual(
            fix_inline_tag_spacing('<p>O universo de<em>Duna</em>é vasto.</p>'),
            '<p>O universo de <em>Duna</em> é vasto.</p>',
        )
        self.assertEqual(
            fix_inline_tag_spacing('<p>Leia o<i>Silmarillion</i>, um clássico (<em>imperdível</em>).</p>'),
            '<p>Leia o <i>Silmarillion</i>, um clássico (<em>imperdível</em>).</p>',
        )
        self.assertEqual(
            fix_inline_tag_spacing('<p>Já com espaço de <em>Duna</em> e <strong><em>Frank Herbert</em></strong>.</p>'),
            '<p>Já com espaço de <em>Duna</em> e <strong><em>Frank Herbert</em></strong>.</p>',
        )
        self.assertEqual(
            fix_inline_tag_spacing('<p>Saga de<strong><em>Duna</em></strong>é clássica e de<em> Lord of the Mysteries </em>também.</p>'),
            '<p>Saga de <strong><em>Duna</em></strong> é clássica e de <em>Lord of the Mysteries</em> também.</p>',
        )
        # Casos reais reportados em produção (spans, pontuação colada, zero-width spaces, copy-paste)
        real_cases = [
            (
                '<p>A história de\u200b<i>Lord of the Mysteries</i>\u200bé única e <em>Lord of the Mysteries</em>não é comum.</p>',
                'A história de Lord of the Mysteries é única e Lord of the Mysteries não é comum.',
            ),
            (
                '<p>Da série<span><em>As Crônicas</em></span> na HBO,<em>Game of Thrones</em>não decepciona.</p>',
                'Da série As Crônicas na HBO, Game of Thrones não decepciona.',
            ),
            (
                '<p>Em<em>Dune (2021)</em>falamos sobre<a href="/duna/"><em>Duna</em></a>de Frank Herbert e por que<span><i>Duna</i></span>influenciou tantos autores.</p>',
                'Em Dune (2021) falamos sobre Duna de Frank Herbert e por que Duna influenciou tantos autores.',
            ),
        ]
        from django.utils.html import strip_tags
        for raw_html, expected_plain in real_cases:
            cleaned_html = fix_inline_tag_spacing(raw_html)
            self.assertEqual(strip_tags(cleaned_html), expected_plain)

    def test_strip_raw_citations_removes_numeric_references_only(self):
        self.assertEqual(
            strip_raw_citations('Devoradores de Estrelas estreou bem [2] e bateu recordes [3][4].'),
            'Devoradores de Estrelas estreou bem e bateu recordes.',
        )
        self.assertEqual(
            strip_raw_citations('Duel Masters segue popular [1, 2] entre leitores [1-3]!'),
            'Duel Masters segue popular entre leitores!',
        )
        # Mantém links Markdown [1](https://...) intactos
        self.assertEqual(
            strip_raw_citations('Veja a fonte [1](https://example.com).'),
            'Veja a fonte [1](https://example.com).',
        )

    def test_sanitize_imported_news_html_and_rss_clean_text(self):
        raw_html = '<p>A adaptação de<em>Duna</em>chegou [2] aos cinemas [3].</p>'
        self.assertEqual(
            sanitize_imported_news_html(raw_html),
            '<p>A adaptação de <em>Duna</em> chegou aos cinemas.</p>',
        )

        aggregator = RSSAggregator.__new__(RSSAggregator)
        cleaned = aggregator._clean_text('<p>Obra de<em>Duna</em>[2]</p><p>Continua [3].</p>')
        self.assertEqual(cleaned, 'Obra de Duna Continua.')

    def test_gemini_create_article_sanitizes_citations_and_italics(self):
        service = GeminiNewsService.__new__(GeminiNewsService)
        service.provider = 'groq'
        service.model_name = 'test-model'

        long_body = ' '.join(['palavra'] * 160)
        fake_json = (
            '{"title": "Novidade de Duna [2]", '
            '"content": "<p>O universo de<em>Duna</em>chegou [2] com força [3]. ' + long_body + '</p>", '
            '"excerpt": "Resumo sobre Duna [2].", '
            '"meta_description": "Meta Duna [1]", '
            '"tags": ["duna"]}'
        )
        with patch.object(service, '_call_ai', return_value=fake_json):
            result = service.create_article({
                'title': 'Duna',
                'description': 'Descrição',
                'source_name': 'Fonte',
                'link': 'https://example.com/duna',
            })

        self.assertIn('de <em>Duna</em> chegou com força.', result['content'])
        self.assertNotIn('[2]', result['content'])
        self.assertNotIn('[3]', result['content'])
        self.assertEqual(result['title'], 'Novidade de Duna')
        self.assertEqual(result['excerpt'], 'Resumo sobre Duna.')


class NewsArticleRenderingTestCase(TestCase):
    """Testes de renderização para 3 artigos: com quiz, longo e curto."""

    def setUp(self):
        self.author = User.objects.create_user(
            username='editor_news',
            email='editor@example.com',
            password='StrongPassword!2027',
        )
        self.category = Category.objects.create(
            name='Adaptações',
            slug='adaptacoes',
        )
        self.pub_dt = timezone.make_aware(datetime(2026, 7, 31, 11, 54, 42))

    def test_three_articles_date_quiz_pluralize_and_italic_spacing(self):
        # 1. Artigo com quiz e itálico colado
        quiz_article = Article.objects.create(
            title='O Silmarillion em Foco',
            slug='o-silmarillion-em-foco',
            content_type='news',
            excerpt='Resumo do Silmarillion.',
            content='<p>A mitologia de<em>O Silmarillion</em>inspira leitores há décadas.</p>',
            category=self.category,
            author=self.author,
            is_published=True,
            published_at=self.pub_dt,
        )
        Quiz.objects.create(
            title='Quiz Silmarillion',
            slug='quiz-silmarillion',
            description='Teste seus conhecimentos sobre Tolkien.',
            category=self.category,
            related_article=quiz_article,
            is_active=True,
            times_completed=1,
        )
        ArticleComment.objects.create(
            article=quiz_article,
            user=self.author,
            content='Ótima matéria!',
            is_active=True,
        )

        # 2. Artigo longo com múltiplos itálicos colados
        long_article = Article.objects.create(
            title='Duna: Análise Completa',
            slug='duna-analise-completa',
            content_type='article',
            excerpt='Análise aprofundada da saga.',
            content=(
                '<p>O legado de<em>Duna</em>continua crescendo. '
                + ('<p>Texto detalhado sobre <i>Arrakis</i> e Frank Herbert.</p>' * 15)
                + '</p>'
            ),
            category=self.category,
            author=self.author,
            is_published=True,
            published_at=self.pub_dt,
        )

        # 3. Artigo curto (evento com event_date)
        short_article = Article.objects.create(
            title='Encontro Literário Rápido',
            slug='encontro-literario-rapido',
            content_type='event',
            excerpt='Chamada breve.',
            content='<p>Evento oficial de<em>Fantasia</em>no sábado.</p>',
            category=self.category,
            author=self.author,
            is_published=True,
            published_at=self.pub_dt,
            event_date=self.pub_dt,
        )

        for article in (quiz_article, long_article, short_article):
            resp = self.client.get(reverse('news:article_detail', kwargs={'slug': article.slug}))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, '31/07/2026 às 11:54')
            self.assertNotContains(resp, 'à42')
            self.assertNotContains(resp, 'à54')
            self.assertNotContains(resp, '{{ quiz.times_completed')
            self.assertNotContains(resp, 'pluralize')

        # Conferir especificamente o artigo com quiz e o espaçamento ao redor de itálicos
        resp_quiz = self.client.get(reverse('news:article_detail', kwargs={'slug': quiz_article.slug}))
        self.assertContains(resp_quiz, '1 pessoa já fez este quiz')
        self.assertContains(resp_quiz, 'de <em>O Silmarillion</em> inspira')

        resp_long = self.client.get(reverse('news:article_detail', kwargs={'slug': long_article.slug}))
        self.assertContains(resp_long, 'de <em>Duna</em> continua')

        resp_short = self.client.get(reverse('news:article_detail', kwargs={'slug': short_article.slug}))
        self.assertContains(resp_short, 'de <em>Fantasia</em> no sábado.')

    def test_internal_figures_render_with_or_without_figcaption(self):
        # 1. Padrão Cosmere (ID 59): <figure><img> sem figcaption seguido de <p> de legenda
        cosmere_html = (
            '<figure class="image"><img style="aspect-ratio:2048/1152;" '
            'src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/cosmere.webp" '
            'width="2048" height="1152"></figure>'
            '<p>Arte gerada por IA pela CG Bookstore: cavaleiro diante de cidade fantástica do Cosmere.</p>'
            '<p>Parágrafo normal do texto do artigo.</p>'
        )
        cosmere_out = normalize_article_figures(cosmere_html)
        self.assertIn('<figcaption>Arte gerada por IA pela CG Bookstore: cavaleiro diante de cidade fantástica do Cosmere.</figcaption></figure>', cosmere_out)
        self.assertIn('alt="Arte gerada por IA pela CG Bookstore: cavaleiro diante de cidade fantástica do Cosmere."', cosmere_out)
        self.assertIn('<p>Parágrafo normal do texto do artigo.</p>', cosmere_out)

        # 2. Padrão Lord of the Mysteries / Yomi / Solo Leveling (IDs 68, 65, 66): <figure><img> sem figcaption seguido de parágrafo normal
        lotm_html = (
            '<figure class="image"><img style="aspect-ratio:2048/1152;" '
            'src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/lotm.webp" '
            'width="2048" height="1152"></figure>'
            '<p>Para navegar em um mundo controlado por igrejas ortodoxas, Klein usa um artefato.</p>'
        )
        lotm_out = normalize_article_figures(lotm_html)
        self.assertIn('<figure class="image"><img ', lotm_out)
        self.assertIn('src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/lotm.webp"', lotm_out)
        self.assertIn('alt="Imagem ilustrativa do artigo"', lotm_out)
        self.assertNotIn('<figcaption>', lotm_out)
        self.assertIn('<p>Para navegar em um mundo controlado por igrejas ortodoxas, Klein usa um artefato.</p>', lotm_out)

        # 3. Padrão Yona / Svetlana / Big Girls (IDs 48, 47, 51): já possui <figcaption> e alt
        yona_html = (
            '<figure class="image"><img style="aspect-ratio:2048/1152;" '
            'src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/yona.webp" '
            'alt="Arte gerada por IA pela CG Bookstore: Yona e Hak" width="2048" height="1152">'
            '<figcaption>Arte gerada por IA pela CG Bookstore: Yona e Hak</figcaption></figure>'
            '<p>Texto seguinte sobre o mangá.</p>'
        )
        yona_out = normalize_article_figures(yona_html)
        self.assertEqual(yona_out.count('<figcaption>'), 1)
        self.assertIn('alt="Arte gerada por IA pela CG Bookstore: Yona e Hak"', yona_out)
        self.assertIn('<p>Texto seguinte sobre o mangá.</p>', yona_out)

        # 4. Renderização pública completa via view article_detail
        art = Article.objects.create(
            title='Cosmere Teste Figure',
            slug='cosmere-teste-figure',
            content_type='news',
            excerpt='Resumo Cosmere.',
            content=cosmere_html + lotm_html + yona_html,
            category=self.category,
            author=self.author,
            is_published=True,
            published_at=self.pub_dt,
        )
        resp = self.client.get(reverse('news:article_detail', kwargs={'slug': art.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'cosmere.webp')
        self.assertContains(resp, 'lotm.webp')
        self.assertContains(resp, 'yona.webp')
        self.assertContains(resp, '<figcaption>Arte gerada por IA pela CG Bookstore: cavaleiro diante de cidade fantástica do Cosmere.</figcaption>')
        self.assertContains(resp, 'alt="Imagem ilustrativa do artigo"')

    def test_article_admin_form_blocks_accidental_truncation_and_allows_draft_figure_save(self):
        from django.conf import settings
        from news.admin import ArticleAdminForm

        # 1. CKEditor 5 'extends' expõe toggleImageCaption/imageTextAlternative e htmlSupport para figure/figcaption
        ext_cfg = settings.CKEDITOR_5_CONFIGS['extends']
        self.assertIn('toggleImageCaption', ext_cfg['image']['toolbar'])
        self.assertIn('imageTextAlternative', ext_cfg['image']['toolbar'])
        allowed_names = {entry['name'] for entry in ext_cfg['htmlSupport']['allow']}
        self.assertTrue({'figure', 'figcaption', 'img'}.issubset(allowed_names))

        # 2. Artigo rascunho longo (simula Duna antes da inserção de imagem interna)
        long_original = (
            '<h2>Duna</h2><p>' + ('Texto completo sobre Arrakis e Frank Herbert. ' * 25) + '</p>'
        )
        draft = Article.objects.create(
            title='Rascunho Teste Truncamento',
            slug='rascunho-teste-truncamento',
            content_type='article',
            excerpt='Resumo do rascunho.',
            content=long_original,
            featured_image='news/featured/duna_draft.webp',
            category=self.category,
            author=self.author,
            is_published=False,
        )

        base_data = {
            'title': draft.title,
            'slug': draft.slug,
            'subtitle': '',
            'content_type': 'article',
            'excerpt': draft.excerpt,
            'category': str(self.category.pk),
            'author': str(self.author.pk),
            'priority': '2',
            'views_count': '0',
            'is_published': '',
        }

        # 3. Inserção válida de <figure><figcaption> preservando o restante do texto salva normalmente
        with_figure = (
            '<figure class="image"><img src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/duna.webp" width="2048" height="1152">'
            '<figcaption>Arte gerada por IA pela CG Bookstore: deserto de Arrakis.</figcaption></figure>'
            + long_original
        )
        ok_form = ArticleAdminForm(data={**base_data, 'content': with_figure}, instance=draft)
        self.assertTrue(ok_form.is_valid(), ok_form.errors)
        ok_form.save()
        draft.refresh_from_db()
        self.assertIn('<figcaption>Arte gerada por IA pela CG Bookstore: deserto de Arrakis.</figcaption>', draft.content)

        # 4. Truncamento acidental (>50% de perda) é bloqueado antes de gravar no banco
        truncated_payload = (
            '<h2>Duna</h2><figure class="image"><img src="https://pub-1ac943884da64337bc536c801f84cc79.r2.dev/duna.webp">'
            '<figcaption>Arte gerada por IA.</figcaption></figure>'
        )
        blocked_form = ArticleAdminForm(data={**base_data, 'content': truncated_payload}, instance=draft)
        self.assertFalse(blocked_form.is_valid())
        self.assertIn('content', blocked_form.errors)
        self.assertIn('Proteção contra truncamento', str(blocked_form.errors['content']))

        # 5. Redução intencional só passa com confirm_content_reduction marcado
        confirmed_form = ArticleAdminForm(
            data={**base_data, 'content': truncated_payload, 'confirm_content_reduction': 'on'},
            instance=draft,
        )
        self.assertTrue(confirmed_form.is_valid(), confirmed_form.errors)


class MemoryOptimizationTestCase(TestCase):
    """Testes das otimizações de memória para instância 512MB no Render."""

    def test_gunicorn_config_defaults_safe_for_512mb(self):
        import importlib
        import os
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('WEB_CONCURRENCY', None)
            os.environ.pop('GUNICORN_MAX_REQUESTS', None)
            os.environ.pop('GUNICORN_WORKER_TMP_DIR', None)
            mod = importlib.import_module('config.deployment.gunicorn_config')
            mod = importlib.reload(mod)
            self.assertEqual(mod.workers, 1)
            self.assertEqual(mod.threads, 4)
            self.assertEqual(mod.max_requests, 250)
            self.assertEqual(mod.worker_tmp_dir, '/tmp')

    def test_upload_memory_limits_configured(self):
        from django.conf import settings
        self.assertEqual(settings.FILE_UPLOAD_MAX_MEMORY_SIZE, 512 * 1024)
        self.assertEqual(settings.DATA_UPLOAD_MAX_MEMORY_SIZE, 10 * 1024 * 1024)

    def test_extract_file_metadata_reads_stream_once(self):
        import io
        from PIL import Image
        from core.models.image_rights import ImageRightsRecord

        buf = io.BytesIO()
        Image.new('RGB', (120, 80), color=(20, 40, 60)).save(buf, format='WEBP')
        raw_bytes = buf.getvalue()

        open_calls = []

        class FakeFieldFile:
            name = 'news/featured/sample.webp'

            def open(self, mode='rb'):
                open_calls.append(mode)
                return io.BytesIO(raw_bytes)

        meta = ImageRightsRecord.extract_file_metadata(FakeFieldFile())
        self.assertEqual(len(open_calls), 1)
        self.assertTrue(meta['checksum'])
        self.assertEqual(meta['width'], 120)
        self.assertEqual(meta['height'], 80)
        self.assertGreater(meta['size_kb'], 0)

    def test_article_admin_optimizes_related_books_queryset(self):
        from django.contrib.admin.sites import AdminSite
        from django.test import RequestFactory
        from news.admin import ArticleAdmin

        admin_inst = ArticleAdmin(Article, AdminSite())
        self.assertIn('category', admin_inst.list_select_related)
        self.assertIn('author', admin_inst.list_select_related)
        req = RequestFactory().get('/admin/news/article/1/change/')
        field = Article._meta.get_field('related_books')
        formfield = admin_inst.formfield_for_manytomany(field, req)
        deferred_fields, is_defer = formfield.queryset.query.deferred_loading
        self.assertFalse(is_defer)
        self.assertEqual(set(deferred_fields), {'id', 'title'})

