"""
Model de Livro.
Representa livros com suporte completo à integração com Google Books API.
"""

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.urls import reverse
from .author import Author
from .category import Category
from .serie import Serie


class BookQuerySet(models.QuerySet):
    """QuerySet customizado para livros com helpers de visibilidade pública."""

    def published(self):
        """Retorna apenas livros publicados e visíveis no catálogo público."""
        return self.filter(status_publicacao='published')

    def drafts(self):
        """Retorna apenas livros em rascunho."""
        return self.filter(status_publicacao='draft')


class Book(models.Model):
    """
    Modelo principal de livro com suporte a dados do Google Books API.

    Campos locais: informações do catálogo próprio da livraria.
    Campos Google Books: sincronização com a API do Google Books.
    """

    STATUS_PUBLICACAO_CHOICES = [
        ('draft', 'Rascunho'),
        ('published', 'Publicado'),
    ]

    AVALIACAO_FONTE_CHOICES = [
        ('amazon', 'Amazon'),
        ('goodreads', 'Goodreads'),
        ('skoob', 'Skoob'),
        ('cgbookstore', 'Leitores CG Bookstore'),
        ('google_books', 'Google Books'),
        ('other', 'Outra Fonte'),
    ]

    AI_ANALYSIS_STATUS_CHOICES = [
        ('not_generated', 'Não Gerado'),
        ('pending_review', 'Gerado por IA — Pendente de Revisão'),
        ('approved', 'Revisado/Aprovado'),
        ('manual', 'Gerado Manualmente'),
        ('error', 'Erro'),
    ]

    objects = BookQuerySet.as_manager()

    # ========== CAMPOS PRINCIPAIS (CATÁLOGO LOCAL) ==========
    title = models.CharField(
        max_length=300,
        verbose_name="Título"
    )
    slug = models.SlugField(
        unique=True,
        blank=True,
        max_length=350
    )
    author = models.ForeignKey(
        Author,
        on_delete=models.SET_NULL,
        related_name='books',
        verbose_name="Autor",
        null=True,
        blank=True
    )
    co_authors = models.ManyToManyField(
        Author,
        blank=True,
        related_name='coauthored_books',
        verbose_name="Coautores",
        help_text="Autores adicionais ou coautores da obra (opcional)."
    )
    tradutor = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name="Tradutor(a)",
        help_text="Nome do tradutor ou tradutora desta edição (ex: Alexandre D'Elia)."
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        related_name='books',
        verbose_name="Categoria"
    )
    serie = models.ForeignKey(
        Serie,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='books',
        verbose_name="Série",
        help_text="Série, trilogia ou saga à qual este livro pertence (opcional)."
    )
    volume_serie = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Volume da Série",
        help_text="Número do volume dentro da série (ex: 1, 2, 3)."
    )
    ordem_serie = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Ordem na Série",
        help_text="Ordem numérica de leitura (opcional; usa o volume se não preenchido)."
    )
    status_publicacao = models.CharField(
        max_length=20,
        choices=STATUS_PUBLICACAO_CHOICES,
        default='draft',
        db_index=True,
        verbose_name="Status de Publicação",
        help_text="Livros em rascunho não aparecem no site público, busca, home ou sitemap."
    )
    description = models.TextField(
        verbose_name="Descrição",
        blank=True,
        null=True
    )
    publication_date = models.DateField(
        verbose_name="Data de Publicação"
    )
    isbn = models.CharField(
        max_length=14,
        unique=True,
        null=True,
        blank=True,
        verbose_name="ISBN",
        help_text="ISBN-13 (ex: 978-0394534435) ou ISBN-10"
    )


    publisher = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Editora"
    )

    # ========== CRÉDITOS DE ILUSTRAÇÃO E IDADE DE LEITURA (PROTEÇÃO JURÍDICA) ==========
    has_illustrator = models.BooleanField(
        default=False,
        verbose_name="Possui Ilustrador?",
        help_text="Marque se a obra possui ilustrador ou artista responsável pelas artes/ilustrações."
    )
    illustrator_name = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name="Nome do Ilustrador",
        help_text="Nome do artista/ilustrador responsável pelas ilustrações (para crédito legal de direitos autorais)."
    )
    reading_age = models.CharField(
        max_length=50,
        blank=True,
        default='',
        verbose_name="Idade de Leitura / Faixa Etária",
        help_text="Faixa etária recomendada para leitura (ex: Livre, 10+ anos, 14+ anos, 18+ anos, Infanto-Juvenil)."
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Preço Médio",
        null=True,
        blank=True,
        help_text="Valor médio de mercado (informativo)"
    )
    preco_data_coleta = models.DateField(
        null=True,
        blank=True,
        verbose_name="Data da Coleta do Preço",
        help_text="Data em que o preço médio foi conferido na loja parceira."
    )


    # ========== CAMPOS DE PARCEIRO COMERCIAL ==========
    purchase_partner_name = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Parceiro Comercial",
        help_text="Nome do parceiro onde o livro pode ser adquirido (ex: Amazon, Saraiva, Cultura)"
    )
    purchase_partner_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="Link para Compra",
        help_text="URL completa da página do livro no site do parceiro comercial"
    )

    cover_image = models.ImageField(
        upload_to='books/covers/',
        blank=True,
        null=True,
        verbose_name="Imagem de Capa"
    )
    cover_license = models.CharField(
        max_length=50,
        blank=True,
        default='pending',
        choices=[
            ('publisher_authorized', 'Autorizada pela Editora'),
            ('press_kit', 'Press Kit Oficial'),
            ('affiliate_api', 'API Oficial / Parceiro Afiliado'),
            ('public_domain', 'Domínio Público'),
            ('creative_commons', 'Creative Commons'),
            ('pending', 'Pendente de Autorização'),
        ],
        verbose_name='Licença da Capa'
    )
    cover_authorization_ref = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Referência / Protocolo de Autorização',
        help_text='Ex: E-mail Assessoria HarperCollins em 15/12/2026 ou Domínio Público'
    )
    cover_source_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        verbose_name='URL de Origem da Capa'
    )

    # ========== CAMPOS DE INTEGRAÇÃO COM GOOGLE BOOKS API ==========
    google_books_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        verbose_name="ID Google Books",
        help_text="ID único do volume na API do Google Books"
    )
    subtitle = models.CharField(
        max_length=500,
        null=True,
        blank=True,
        verbose_name="Subtítulo"
    )
    page_count = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Número de Páginas"
    )
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Avaliação Média",
        help_text="De 0.00 a 5.00 (dados do Google Books)"
    )
    ratings_count = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Total de Avaliações",
        help_text="Número de avaliações no Google Books"
    )
    avaliacao_fonte = models.CharField(
        max_length=50,
        choices=AVALIACAO_FONTE_CHOICES,
        blank=True,
        default='',
        verbose_name="Fonte da Avaliação",
        help_text="Origem da avaliação média exibida (ex: Amazon, Goodreads, Skoob, Leitores CG Bookstore)."
    )
    avaliacao_data = models.DateField(
        null=True,
        blank=True,
        verbose_name="Data da Coleta da Avaliação",
        help_text="Data em que a avaliação média foi coletada."
    )
    preview_link = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        verbose_name="Link de Preview",
        help_text="Link para visualizar preview no Google Books"
    )
    info_link = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        verbose_name="Link de Informações",
        help_text="Link para página de informações no Google Books"
    )
    language = models.CharField(
        max_length=10,
        default='pt',
        verbose_name="Idioma",
        help_text="Código ISO 639-1 (ex: pt, en, es, fr)"
    )

    # ========== FORMATOS DE LEITURA DISPONÍVEIS ==========
    available_kindle = models.BooleanField(
        default=False,
        verbose_name="Disponível em Kindle",
        help_text="Marque se o livro está disponível no formato Kindle/eBook"
    )
    available_audiobook = models.BooleanField(
        default=False,
        verbose_name="Disponível em Audiolivro",
        help_text="Marque se o livro está disponível no formato Audiolivro"
    )
    available_print = models.BooleanField(
        default=False,
        verbose_name="Disponível em Livro Físico",
        help_text="Marque se o livro está disponível no formato impresso"
    )
    available_pdf = models.BooleanField(
        default=False,
        verbose_name="Disponível em PDF",
        help_text="Marque se o livro está disponível no formato PDF"
    )

    # ========== PRÉ-VENDA / LANÇAMENTO ==========
    is_presale = models.BooleanField(
        default=False,
        verbose_name="Em Pré-Venda",
        help_text="Marque se este livro está em pré-venda / pré-lançamento"
    )
    presale_release_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Data Prevista de Lançamento",
        help_text="Data prevista para o lançamento oficial do livro"
    )
    presale_info = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="Mensagem de Pré-Venda",
        help_text="Texto de destaque exibido na página do livro (ex: 'Garanta já o seu exemplar antes do lançamento!')"
    )

    # ========== DESTAQUE / INFORMAÇÃO ESPECIAL ==========
    show_highlight = models.BooleanField(
        default=False,
        verbose_name="Exibir Mensagem de Destaque",
        help_text="Se marcado, exibirá uma mensagem personalizada em destaque na cor verde."
    )
    highlight_message = models.TextField(
        blank=True,
        null=True,
        verbose_name="Mensagem de Destaque",
        help_text="Texto que aparecerá no topo da página de detalhes (ex: 'Participe do evento com o autor!')"
    )

    # ========== ANÁLISES DE IA (PERSISTÊNCIA E REVISÃO) ==========
    ai_review = models.JSONField(
        null=True,
        blank=True,
        verbose_name="Análise de IA (JSON)"
    )
    ai_expanded_analysis = models.JSONField(
        null=True,
        blank=True,
        verbose_name="Análise Expandida de IA (JSON)"
    )
    ai_analysis_status = models.CharField(
        max_length=25,
        choices=AI_ANALYSIS_STATUS_CHOICES,
        default='not_generated',
        db_index=True,
        verbose_name="Status da Análise de IA",
        help_text="Análises geradas por IA nascem pendentes de revisão e só ficam visíveis publicamente após aprovação."
    )
    ai_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_book_ai_analyses',
        verbose_name="Análise de IA Revisada por"
    )
    ai_reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Data da Revisão da Análise de IA"
    )

    # ========== METADADOS ==========
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        verbose_name = "Livro"
        verbose_name_plural = "Livros"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['isbn']),
            models.Index(fields=['google_books_id']),
            models.Index(fields=['created_at']),
            # Índices adicionados para otimizar o Django Admin:
            # - 'title': usado em search_fields com prefixo '^' (LIKE 'texto%')
            # - 'publication_date': usado em date_hierarchy e list_filter
            # - 'is_presale': usado em list_filter
            models.Index(fields=['title'], name='core_book_title_idx'),
            models.Index(fields=['publication_date'], name='core_book_pub_date_idx'),
            models.Index(fields=['is_presale'], name='core_book_presale_idx'),
        ]

    def save(self, *args, **kwargs):
        """Gera slug automaticamente a partir do título, garantindo unicidade."""
        if not self.slug:
            max_slug_len = self._meta.get_field('slug').max_length or 350
            base_slug = slugify(self.title)[:max_slug_len - 15].rstrip('-') or 'livro'
            slug = base_slug
            counter = 1
            
            # Verificar se slug já existe (excluindo o próprio objeto se for update)
            while Book.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        """Retorna a URL da página de detalhes do livro."""
        return reverse('core:book_detail', kwargs={'slug': self.slug})

    def __str__(self):
        return self.title

    # ========== PROPRIEDADES COMPUTADAS ==========
    @property
    def rating_stars(self):
        """Retorna o número de estrelas cheias para exibição (0-5)."""
        if self.average_rating:
            return int(self.average_rating)
        return 0

    @property
    def rating_percentage(self):
        """Retorna a porcentagem da avaliação para renderizar estrelas."""
        if self.average_rating:
            return (self.average_rating / 5) * 100
        return 0

    @property
    def has_google_books_data(self):
        """Verifica se o livro possui dados sincronizados do Google Books."""
        return bool(self.google_books_id)

    @property
    def has_valid_cover(self):
        """
        Verifica se o livro possui uma capa válida (não genérica) e permitida para exibição pública.
        Retorna True se houver uma imagem de capa local ou resolvida remotamente (Open Library Covers API)
        e liberada pela governança de direitos autorais.
        """
        from core.services.book_cover_resolution_service import BookCoverResolutionService
        return BookCoverResolutionService.has_valid_cover(self)

    @property
    def cover_image_url(self):
        """
        Retorna a URL da capa com cache-buster baseado no updated_at (quando local)
        ou a URL canônica remota oficial da Open Library Covers API (quando remota).
        Se a imagem estiver suspensa administrativamente ou contestada,
        retorna None para garantir o fallback visual automático.
        """
        from core.services.book_cover_resolution_service import BookCoverResolutionService
        return BookCoverResolutionService.get_cover_url(self)

    @property
    def affiliate_partner(self):
        """
        Retorna a instância do AffiliatePartner ativo correspondente a este livro, ou None.
        """
        from partners.services.affiliate_service import AffiliateService
        return AffiliateService.get_partner_for_book(self)

    @property
    def affiliate_url(self):
        """
        Retorna a URL local de redirecionamento que registra o clique e gera o link de afiliado.
        """
        from django.urls import reverse
        from partners.services.affiliate_service import AffiliateService
        
        if not self.purchase_partner_url:
            return ""
            
        partner = AffiliateService.get_partner_for_book(self)
        if partner:
            return reverse('partners:redirect_to_partner', kwargs={'book_id': self.id, 'partner_id': partner.id})
        
        return reverse('partners:redirect_to_partner_no_id', kwargs={'book_id': self.id})

    @property
    def affiliate_button_class(self):
        """
        Retorna a classe CSS para o botão de compra.
        Se o parceiro tiver cor_botao configurada, usa-a. Caso contrário, usa btn-success.
        """
        partner = self.affiliate_partner
        if partner and partner.cor_botao:
            return partner.cor_botao
        return 'btn-success'

    @property
    def affiliate_icon_class(self):
        """
        Retorna a classe do FontAwesome para o ícone do botão de compra.
        Se o parceiro tiver icone configurado, usa-o. Caso contrário, usa fas fa-shopping-cart.
        """
        partner = self.affiliate_partner
        if partner and partner.icone:
            return partner.icone
        return 'fas fa-shopping-cart'

    @property
    def affiliate_display_name(self):
        """
        Retorna o nome de exibição do parceiro (ex: Amazon).
        Se houver parceiro ativo correspondente, usa o nome dele.
        Caso contrário, faz o fallback para purchase_partner_name.
        """
        partner = self.affiliate_partner
        if partner:
            return partner.nome
        return self.purchase_partner_name or "loja parceira"

    @property
    def is_published(self):
        """Retorna True se o livro estiver publicado para exibição pública."""
        return self.status_publicacao == 'published'

    @property
    def serie_display(self):
        """Retorna a formatação legível da série e volume (ex: 'Red Rising — Volume 1')."""
        if not self.serie:
            return ''
        if self.volume_serie is not None:
            return f"{self.serie.name} — Volume {self.volume_serie}"
        return self.serie.name

    @property
    def avaliacao_fonte_display(self):
        """Retorna o rótulo legível da fonte da avaliação média."""
        if self.avaliacao_fonte:
            return self.get_avaliacao_fonte_display()
        return ''

    @property
    def is_ai_analysis_public(self):
        """Retorna True apenas quando a análise de IA foi aprovada ou cadastrada manualmente."""
        return self.ai_analysis_status in ('approved', 'manual')

    def get_all_authors(self):
        """Retorna lista ordenada sem duplicidades com o autor principal e eventuais coautores."""
        authors = []
        seen_ids = set()
        if self.author:
            authors.append(self.author)
            seen_ids.add(self.author_id)
        if self.pk:
            for co_author in self.co_authors.all():
                if co_author.id not in seen_ids:
                    authors.append(co_author)
                    seen_ids.add(co_author.id)
        return authors

    @property
    def metadata_completeness(self):
        """
        Retorna a porcentagem de preenchimento dos metadados do livro.
        """
        fields = [
            bool(self.cover_image and self.cover_image.name),
            bool(self.description),
            bool(self.page_count),
            bool(self.publication_date),
            bool(self.category),
            bool(self.isbn)
        ]
        populated = sum(fields)
        return int((populated / len(fields)) * 100)

    @property
    def metadata_source_display(self):
        """
        Retorna uma representação legível da origem dos metadados.
        """
        if self.google_books_id:
            return "Google Books API"
        return "Cadastro Interno"

