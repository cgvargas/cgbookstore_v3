"""
Middlewares customizados.
"""

import logging
import os
import time

from django.http import JsonResponse
from django.shortcuts import render
from django_ratelimit.exceptions import Ratelimited

logger = logging.getLogger(__name__)


def _get_process_rss_mb():
    """Retorna o RSS atual do processo em MB (Linux/Render) sem dependências externas."""
    try:
        with open('/proc/self/status', 'r', encoding='utf-8') as f:
            for line in f:
                if line.startswith('VmRSS:'):
                    kb = int(line.split()[1])
                    return kb / 1024.0
    except Exception:
        pass
    try:
        import resource
        rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if rss_kb > 0:
            return rss_kb / 1024.0
    except Exception:
        pass
    return None


class RateLimitMiddleware:
    """
    Middleware para tratar exceções de rate limiting.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, Ratelimited):
            # Se for requisição AJAX/JSON, retornar JSON
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'error': 'Limite de requisições excedido. Tente novamente mais tarde.',
                    'status': 429
                }, status=429)

            # Senão, retornar página HTML
            return render(request, 'errors/429.html', {
                'message': 'Você atingiu o limite de requisições. Por favor, aguarde alguns minutos.'
            }, status=429)

        return None


class PerformanceMonitoringMiddleware:
    """
    Middleware para monitorar tempo de resposta e picos de memória RSS das requisições.
    Útil para identificar gargalos e prevenir OOM em produção (Render 512MB).
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.memory_alert_mb = float(os.getenv('MEMORY_ALERT_THRESHOLD_MB', '380'))

    def __call__(self, request):
        start_time = time.time()

        # Processa a requisição
        response = self.get_response(request)

        duration = time.time() - start_time

        # Adiciona header de Server-Timing para inspeção no DevTools do navegador
        response['Server-Timing'] = f"backend;dur={duration * 1000:.2f};desc=\"Django Backend Processing\""

        # Loga requisições lentas (mais de 1.5 segundos) como WARNING para fácil visualização
        if duration > 1.5:
            logger.warning(f"[PERFORMANCE ALERTA] Requisição Lenta: {request.method} {request.path} levou {duration:.2f}s")

        # Alerta antecipado de memória RSS antes de atingir 512MB no Render
        rss_mb = _get_process_rss_mb()
        if rss_mb is not None and rss_mb >= self.memory_alert_mb:
            logger.warning(
                f"[MEMORY ALERTA] RSS={rss_mb:.1f}MB (limite={self.memory_alert_mb:.0f}MB) "
                f"em {request.method} {request.path} ({duration:.2f}s)"
            )

        return response
