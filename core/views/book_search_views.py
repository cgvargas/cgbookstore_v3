"""
Views para busca e importação de livros do Google Books (user-facing).
Permite que usuários comuns busquem e adicionem livros à sua biblioteca.
"""

from django.db.models import Q
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from core.utils.google_books_api import (
    search_books,
    get_book_by_id,
    download_cover,
    parse_google_books_date
)
from core.models import Book, Author, Category
import json


@login_required
@require_http_methods(["GET"])
def google_books_search_user(request):
    """
    Busca livros no Google Books API para usuários.

    Parâmetros GET:
    - q (str): Termo de busca geral
    - max_results (int, opcional): Número máximo de resultados (padrão: 10)
    - start_index (int, opcional): Índice inicial para paginação (padrão: 0)

    Retorna JSON:
    - success (bool): Se a operação foi bem-sucedida
    - total_items (int): Total de resultados encontrados
    - books (list): Lista de livros [{google_book_id, title, authors, ...}]
    - message (str, opcional): Mensagem de erro
    """
    try:
        query = request.GET.get('q', '').strip()

        if not query:
            return JsonResponse({
                'success': False,
                'message': 'O termo de busca não foi fornecido.'
            }, status=400)

        # Parâmetros de paginação
        max_results = int(request.GET.get('max_results', 10))
        start_index = int(request.GET.get('start_index', 0))

        # Limitar max_results para evitar sobrecarga
        max_results = min(max_results, 20)

        # Buscar no Google Books
        results = search_books(
            query=query,
            max_results=max_results,
            start_index=start_index
        )

        # Verificar erros
        if 'error' in results:
            return JsonResponse({
                'success': False,
                'message': results['error']
            }, status=500)

        # Verificar se há resultados
        if not results.get('books'):
            return JsonResponse({
                'success': True,
                'total_items': 0,
                'books': [],
                'message': 'Nenhum livro encontrado. Tente outros termos.'
            })

        # Processar resultados para incluir informações úteis
        processed_books = []
        for book in results['books']:
            # Verificar se livro já existe no catálogo local
            isbn = book.get('isbn_13') or book.get('isbn_10')
            exists_in_catalog = False
            local_book_id = None
            local_book_slug = None

            if isbn:
                local_book = Book.objects.filter(isbn=isbn).first()
                if local_book:
                    exists_in_catalog = True
                    local_book_id = local_book.id
                    local_book_slug = local_book.slug

            # Adicionar flags úteis
            book['exists_in_catalog'] = exists_in_catalog
            book['local_book_id'] = local_book_id
            book['local_book_slug'] = local_book_slug

            processed_books.append(book)

        return JsonResponse({
            'success': True,
            'total_items': results.get('total_items', 0),
            'books': processed_books
        })

    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': 'Parâmetros inválidos.'
        }, status=400)
    except Exception as e:
        import traceback
        print(f"ERRO NA API GOOGLE BOOKS: {str(e)}")
        print(traceback.format_exc())
        return JsonResponse({
            'success': False,
            'message': f'Erro ao buscar livros: {str(e)}'
        }, status=500)


def validate_google_book_quality(book_data):
    """
    Valida a qualidade dos dados do livro do Google Books.
    Retorna (is_valid, error_message).
    """
    # 1. Capa Obrigatória
    if not book_data.get('thumbnail'):
        return False, "o livro não possui uma imagem de capa disponível na plataforma externa do Google Books."

    # 2. Autor Definido
    if not book_data.get('authors'):
        return False, "o livro não possui informações de autor(es) cadastradas."

    # 3. ISBN Válido
    if not book_data.get('isbn_13') and not book_data.get('isbn_10'):
        return False, "o livro não possui um código ISBN (10 ou 13) identificado."

    # 4. Descrição Detalhada
    description = book_data.get('description', '')
    if not description or len(description.strip()) < 80:
        return False, "a descrição do livro é inexistente ou muito curta (mínimo de 80 caracteres)."

    # 5. Contagem de Páginas
    page_count = book_data.get('page_count')
    if not page_count or page_count <= 0:
        return False, "a contagem de páginas do livro é inválida ou não informada."

    return True, ""


@login_required
@require_http_methods(["POST"])
def import_google_book_user(request, google_book_id):
    """
    Importa um livro do Google Books para o catálogo local.
    Qualquer usuário autenticado pode importar livros.

    Parâmetros:
    - google_book_id (str): ID do livro no Google Books (via URL)

    Retorna JSON:
    - success (bool): Se a operação foi bem-sucedida
    - message (str): Mensagem de feedback
    - book_id (int): ID do livro no catálogo local
    - book_title (str): Título do livro
    - already_existed (bool): Se o livro já existia no catálogo
    - xp_earned (int, opcional): Pontos de XP ganhos (caso cadastrado)
    """
    try:
        # Buscar dados do livro no Google Books
        book_data = get_book_by_id(google_book_id)

        if not book_data:
            return JsonResponse({
                'success': False,
                'message': 'Não foi possível obter os dados do livro no Google Books.'
            }, status=404)

        # Validação de qualidade para usuários comuns (não superusuários)
        if not request.user.is_superuser:
            is_valid, error_msg = validate_google_book_quality(book_data)
            if not is_valid:
                return JsonResponse({
                    'success': False,
                    'message': (
                        f"Olá! Agradecemos o seu interesse em expandir nosso catálogo. No entanto, {error_msg} "
                        "Para manter nossa biblioteca alinhada às políticas de qualidade e detalhamento de informações verídicas, "
                        "a importação não pôde ser concluída. Sugerimos buscar outra edição ou exemplar com dados mais completos."
                    )
                }, status=400)

        # Verificar se já existe pelo ISBN
        isbn = book_data.get('isbn_13') or book_data.get('isbn_10')

        if isbn:
            existing_book = Book.objects.filter(isbn=isbn).first()
            if existing_book:
                return JsonResponse({
                    'success': True,
                    'message': 'O livro já existe no catálogo!',
                    'book_id': existing_book.id,
                    'book_title': existing_book.title,
                    'already_existed': True
                })

        # Verificar se já existe pelo título (fallback se não tiver ISBN)
        title = book_data.get('title')
        if not isbn and title:
            existing_book = Book.objects.filter(title__iexact=title).first()
            if existing_book:
                return JsonResponse({
                    'success': True,
                    'message': 'O livro já existe no catálogo!',
                    'book_id': existing_book.id,
                    'book_title': existing_book.title,
                    'already_existed': True
                })

        # Criar/buscar autor
        author = None
        authors_list = book_data.get('authors', [])
        if authors_list:
            author_name = authors_list[0]  # Pegar primeiro autor
            author, created = Author.objects.get_or_create(
                name=author_name,
                defaults={
                    'slug': slugify(author_name),
                    'bio': f'Autor(a) de {title}'
                }
            )

        # Criar/buscar categoria
        category = None
        categories_list = book_data.get('categories', [])
        if categories_list:
            category_name = categories_list[0]  # Pegar primeira categoria
            category, created = Category.objects.get_or_create(
                name=category_name,
                defaults={'slug': slugify(category_name)}
            )

        # Criar livro no catálogo local
        book = Book.objects.create(
            title=title,
            subtitle=book_data.get('subtitle', ''),
            slug=slugify(title),
            author=author,
            category=category,
            publisher=book_data.get('publisher', ''),
            publication_date=parse_google_books_date(book_data.get('published_date')),
            isbn=isbn or '',
            page_count=book_data.get('page_count'),
            language=book_data.get('language', 'pt-BR'),
            description=book_data.get('description', ''),
            price=book_data.get('price') or None,
            average_rating=book_data.get('average_rating', 0.0),
            ratings_count=book_data.get('ratings_count', 0),
            preview_link=book_data.get('preview_link', ''),
            info_link=book_data.get('info_link', ''),
            google_books_id=google_book_id
        )

        # Baixar capa (assíncrono, não bloqueia a resposta)
        thumbnail = book_data.get('thumbnail')
        if thumbnail:
            cover_path = download_cover(thumbnail, book.slug)
            if cover_path:
                book.cover_image = cover_path
                book.save()

                # Registro automático de Procedência Técnica
                from core.services.image_rights_provenance_service import ImageRightsProvenanceService
                ImageRightsProvenanceService.register_external_provenance(
                    target_obj=book,
                    image_field_name='cover_image',
                    provider=ImageRightsProvenanceService.PROVIDER_GOOGLE_BOOKS,
                    source_url=thumbnail,
                    provider_asset_id=google_book_id,
                    license_type='google_books',
                    provenance_method='api_download',
                    safe_metadata={
                        'google_book_id': google_book_id,
                        'publisher_declared': book_data.get('publisher'),
                        'published_date': book_data.get('published_date'),
                    },
                    performed_by=request.user,
                    source='integration'
                )

        # Ganho de XP por cadastrar livro novo que não estava na base de dados
        xp_earned = 0
        if hasattr(request.user, 'profile'):
            request.user.profile.add_xp(15)
            xp_earned = 15

        return JsonResponse({
            'success': True,
            'message': f'"{book.title}" foi importado com sucesso!',
            'book_id': book.id,
            'book_title': book.title,
            'already_existed': False,
            'xp_earned': xp_earned
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Erro ao importar o livro: {str(e)}'
        }, status=500)


@login_required
@require_http_methods(["GET"])
def local_books_search_api(request):
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'success': False, 'message': 'O termo de busca não foi fornecido.'}, status=400)

    # Filtro primário por expressão inteira ou ISBN
    basic_q = (
        Q(title__icontains=query) |
        Q(subtitle__icontains=query) |
        Q(author__name__icontains=query) |
        Q(isbn__icontains=query)
    )

    # Filtro secundário: se houver múltiplas palavras, todas devem estar presentes em algum dos campos
    words = [w for w in query.split() if len(w) > 2]
    if len(words) > 1:
        words_q = Q()
        for w in words:
            words_q &= (
                Q(title__icontains=w) |
                Q(subtitle__icontains=w) |
                Q(author__name__icontains=w) |
                Q(isbn__icontains=w)
            )
        filter_q = basic_q | words_q
    else:
        filter_q = basic_q

    books = Book.objects.published().filter(filter_q).distinct()[:10]

    results = [{
        'id': book.id,
        'slug': book.slug,  # Adicionar slug para usar na URL
        'title': book.title,
        'author': book.author.name if book.author else 'N/A',
        'cover': book.cover_image.url if book.cover_image else None,
        'category': book.category.name if book.category else 'N/A',
        'publisher': book.publisher or 'N/A',
    } for book in books]

    return JsonResponse({'success': True, 'books': results})