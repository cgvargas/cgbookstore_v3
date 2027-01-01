"""
Configuração OTIMIZADA do Gunicorn para Render Starter (512MB RAM).

Ajustada para evitar OOM kills (>512MB) durante uploads e edições intensivas no Admin:
- 1 worker padrão (configurável via WEB_CONCURRENCY em caso de upgrade para 2GB)
- 4 threads por worker (concorrência com memória compartilhada)
- Preload app = reduz consumo base de RAM
- Reciclagem frequente de worker (max_requests=250) para conter fragmentação de heap
- worker_tmp_dir em /tmp para não consumir a cota de RAM de /dev/shm
"""

import os

# Bind
bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"

# Render Starter = 512MB RAM -> 1 worker por padrão (~190-230MB RSS base, folga de ~280MB).
# Em caso de upgrade para plano >= 2GB RAM, definir WEB_CONCURRENCY=2 nas env vars do Render.
workers = int(os.getenv('WEB_CONCURRENCY', '1'))

# Threads por worker (memória compartilhada no mesmo processo)
threads = int(os.getenv('GUNICORN_THREADS', '4'))

# Worker class: gthread (baixo consumo de RAM com concorrência por threads)
worker_class = 'gthread'

# Timeouts ajustados para responsividade e uploads de imagem
timeout = int(os.getenv('GUNICORN_TIMEOUT', '60'))
graceful_timeout = 30
keepalive = 2

# Reciclagem proativa de worker para evitar crescimento contínuo de memória (fragmentação/leaks)
max_requests = int(os.getenv('GUNICORN_MAX_REQUESTS', '250'))
max_requests_jitter = int(os.getenv('GUNICORN_MAX_REQUESTS_JITTER', '40'))

# Usar /tmp em vez de /dev/shm para não descontar do limite de 512MB de RAM do container
worker_tmp_dir = os.getenv('GUNICORN_WORKER_TMP_DIR', '/tmp')

# Logging enxuto
accesslog = '-'
errorlog = '-'
loglevel = 'warning'
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)s'

# Preload app = carrega Django antes do fork, economizando RAM
preload_app = True

# Process naming
proc_name = 'cgbookstore'

# Django WSGI
wsgi_app = 'cgbookstore.wsgi:application'

# Worker connections
worker_connections = 1000
