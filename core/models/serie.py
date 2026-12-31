"""
Model de Série Literária.
Agrupa livros pertencentes à mesma coleção, trilogia ou saga.
"""

from django.db import models
from django.utils.text import slugify


class Serie(models.Model):
    """Representa uma série, saga ou coleção literária."""

    name = models.CharField(
        max_length=200,
        unique=True,
        verbose_name="Nome da Série",
        help_text="Nome da série ou saga (ex: Red Rising, O Senhor dos Anéis)."
    )
    slug = models.SlugField(
        max_length=220,
        unique=True,
        blank=True,
        verbose_name="Slug"
    )
    description = models.TextField(
        blank=True,
        default='',
        verbose_name="Descrição",
        help_text="Descrição opcional sobre a série ou ordem de leitura."
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        verbose_name = "Série"
        verbose_name_plural = "Séries"
        ordering = ['name']

    def save(self, *args, **kwargs):
        """Gera slug único automaticamente a partir do nome da série."""
        if not self.slug:
            max_slug_len = self._meta.get_field('slug').max_length or 220
            base_slug = slugify(self.name)[:max_slug_len - 15].rstrip('-') or 'serie'
            slug = base_slug
            counter = 1
            while Serie.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
