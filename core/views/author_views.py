from django.shortcuts import render, get_object_or_404
from django.views.generic import ListView, DetailView
from django.db.models import Count, Avg, Q
from core.models import Author, Book


class AuthorListView(ListView):
    """Lista todos os autores"""
    model = Author
    template_name = 'core/author_list.html'
    context_object_name = 'authors'
    paginate_by = 24  # 24 autores por página (grid 4x6)

    def get_queryset(self):
        """Retorna autores ordenados por nome, com contagem de livros publicados"""
        queryset = Author.objects.annotate(
            books_count=Count(
                'books',
                filter=Q(books__status_publicacao='published'),
                distinct=True,
            )
        ).order_by('name')

        # Busca por nome
        search = self.request.GET.get('q')
        if search:
            queryset = queryset.filter(name__icontains=search)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class AuthorDetailView(DetailView):
    """Detalhes de um autor específico"""
    model = Author
    template_name = 'core/author_detail.html'
    context_object_name = 'author'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Buscar livros publicados do autor (principal ou coautor)
        books = (
            Book.objects.published()
            .filter(Q(author=self.object) | Q(co_authors=self.object))
            .distinct()
            .annotate(reviews_count=Count('user_reviews'))
            .order_by('title')
        )

        context['books'] = books
        context['books_count'] = books.count()

        # Gamificação: Atribui 5 XP por descobrir um novo autor (limite de 30 dias por autor)
        if self.request.user.is_authenticated:
            from django.core.cache import cache
            xp_cache_key = f"xp_author:{self.request.user.id}:{self.object.id}"
            if not cache.get(xp_cache_key):
                self.request.user.profile.add_xp(5)
                cache.set(xp_cache_key, True, 86400 * 30)  # 30 dias

        return context

