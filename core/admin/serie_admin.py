"""
Configuração do Django Admin para o model Serie.
"""

from django.contrib import admin
from django.db.models import Count
from core.models import Serie


@admin.register(Serie)
class SerieAdmin(admin.ModelAdmin):
    """Administração de Séries Literárias."""

    list_display = ['name', 'slug', 'books_count', 'created_at']
    search_fields = ['name', 'slug', 'description']
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ['created_at', 'updated_at']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_books_count=Count('books'))

    def books_count(self, obj):
        return obj._books_count

    books_count.short_description = 'Livros na Série'
    books_count.admin_order_field = '_books_count'
