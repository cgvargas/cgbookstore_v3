"""
Helpers e decorators de permissão para views administrativas customizadas.
Garante que usuários staff não-superusuários tenham permissões explícitas
além de is_staff/is_active.
"""

from functools import wraps
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied


def user_can_view_model(user, app_label, model_name):
    """
    Retorna True se o usuário pode visualizar o modelo no Django Admin
    (is_superuser ou permissão view_<model> / change_<model>).
    """
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    return (
        user.has_perm(f'{app_label}.view_{model_name}')
        or user.has_perm(f'{app_label}.change_{model_name}')
    )


def user_can_add_model(user, app_label, model_name):
    """Retorna True se o usuário pode adicionar o modelo no Django Admin."""
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    return user.is_superuser or user.has_perm(f'{app_label}.add_{model_name}')


def user_can_change_model(user, app_label, model_name):
    """Retorna True se o usuário pode alterar o modelo no Django Admin."""
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    return user.is_superuser or user.has_perm(f'{app_label}.change_{model_name}')


def user_can_delete_model(user, app_label, model_name):
    """Retorna True se o usuário pode excluir o modelo no Django Admin."""
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    return user.is_superuser or user.has_perm(f'{app_label}.delete_{model_name}')


def staff_permission_required(*perms, require_all=True, superuser_only=False):
    """
    Decorator para views do painel administrativo:
    - Exige usuário staff ativo via @staff_member_required (redireciona para login se não for staff).
    - Exige superusuário ou permissões explícitas; caso contrário, retorna HTTP 403 (PermissionDenied).
    """
    def decorator(view_func):
        @staff_member_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser:
                return view_func(request, *args, **kwargs)
            if superuser_only:
                raise PermissionDenied
            if perms:
                has_access = user.has_perms(perms) if require_all else any(user.has_perm(p) for p in perms)
                if not has_access:
                    raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
