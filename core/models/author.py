"""
Model de Autor.
Representa autores de livros com biografia e foto.
"""

from django.db import models
from django.utils.text import slugify


class Author(models.Model):
    """Autor de livros."""

    name = models.CharField(
        max_length=200,
        verbose_name="Nome"
    )

    slug = models.SlugField(
        max_length=220,
        unique=True,
        blank=True,
        verbose_name="Slug"
    )

    bio = models.TextField(
        blank=True,
        null=True,
        verbose_name="Biografia"
    )

    photo = models.ImageField(
        upload_to='authors/photos/',
        blank=True,
        null=True,
        verbose_name="Foto",
        help_text="Foto do autor (recomendado: 400x400px)"
    )

    photo_credit = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Crédito da Foto',
        help_text='Ex: Foto: Nome do Fotógrafo / Wikimedia Commons'
    )

    photo_license = models.CharField(
        max_length=50,
        blank=True,
        default='',
        choices=[
            ('public_domain', 'Domínio Público'),
            ('cc0', 'CC0 (Domínio Público)'),
            ('cc_by', 'Creative Commons (CC BY)'),
            ('cc_by_sa', 'Creative Commons (CC BY-SA)'),
            ('press_kit', 'Press Kit Oficial / Autorizado'),
            ('pending', 'Pendente de Revisão'),
        ],
        verbose_name='Licença da Foto'
    )

    photo_source_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        verbose_name='URL de Origem da Foto'
    )

    # Redes sociais
    website = models.URLField(
        blank=True,
        verbose_name="Website",
        help_text="Site oficial do autor"
    )

    twitter = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Twitter/X",
        help_text="Nome de usuário (sem @)"
    )

    instagram = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Instagram",
        help_text="Nome de usuário (sem @)"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    class Meta:
        verbose_name = "Autor"
        verbose_name_plural = "Autores"
        ordering = ['name']

    def save(self, *args, **kwargs):
        """Gera slug automaticamente a partir do nome, garantindo unicidade."""
        if not self.slug:
            max_slug_len = self._meta.get_field('slug').max_length or 220
            base_slug = slugify(self.name)[:max_slug_len - 15].rstrip('-') or 'autor'
            slug = base_slug
            counter = 1
            # Verificar se o slug já existe (excluindo o próprio objeto se já tem pk)
            while Author.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def get_books_count(self):
        """Retorna quantidade de livros do autor."""
        return self.books.count()

    get_books_count.short_description = "Livros"

    @property
    def has_valid_photo(self):
        """
        Verifica se a foto do autor pode ser exibida publicamente.
        """
        from core.services.image_rights_service import ImageRightsAuditService
        return bool(self.photo and self.photo.name and ImageRightsAuditService.can_display_publicly(self, 'photo'))

    @property
    def photo_url(self):
        """
        Retorna a URL da foto do autor se permitido o uso público, ou None.
        """
        if self.has_valid_photo:
            return self.photo.url
        return None