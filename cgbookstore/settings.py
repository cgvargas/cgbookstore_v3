import json
import logging
import environ
import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Inicializar environ e carregar .env
env = environ.Env()
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

# Supabase Configuration
SUPABASE_URL = env('SUPABASE_URL', default='')
SUPABASE_ANON_KEY = env('SUPABASE_ANON_KEY', default='')
SUPABASE_SERVICE_KEY = env('SUPABASE_SERVICE_KEY', default='')

logger = logging.getLogger(__name__)
# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# Sem fallback: se SECRET_KEY não estiver configurada, o Django NÃO inicia.
SECRET_KEY = env('SECRET_KEY')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env.bool('DEBUG', default=False)

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['localhost', '127.0.0.1'])

# CSRF Trusted Origins para produção
CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=['http://localhost:8000', 'http://127.0.0.1:8000']
)


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',  # Filtros de formatação (intcomma, naturaltime, etc)
    'django.contrib.sites',  # Requerido pelo allauth
    'django.contrib.sitemaps',  # Django Sitemap XML Framework

    # Django-allauth
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    # Providers sociais (sem GitHub)
    'allauth.socialaccount.providers.google',
    'allauth.socialaccount.providers.facebook',

    # Meus Apps
    'core.apps.CoreConfig',
    'chatbot_literario.apps.ChatbotLiterarioConfig',
    'accounts.apps.AccountsConfig',
    'debates',
    'recommendations',
    'finance.apps.FinanceConfig',
    'new_authors.apps.NewAuthorsConfig',
    'news',
    'ereader.apps.EreaderConfig',  # RetroReader - Leitor de E-Books
    'monitoring.apps.MonitoringConfig',  # Sistema de Monitoramento + Alertas WhatsApp
    'partners.apps.PartnersConfig',
    'product_analytics.apps.ProductAnalyticsConfig',  # Analytics de Produto

    # Third-party Apps
    'rest_framework',
    'django_ckeditor_5',  # Editor WYSIWYG CKEditor 5
    # 'django_extensions',  # HTTPS em desenvolvimento - COMENTADO TEMPORARIAMENTE
    
    # Cleanup de arquivos órfãos (DEVE SER O ÚLTIMO APP)
    # Automaticamente deleta arquivos antigos quando ImageField é atualizado ou registro deletado
    'django_cleanup.apps.CleanupConfig',
]

MIDDLEWARE = [
    'django.middleware.gzip.GZipMiddleware',  # OTIMIZAÇÃO: Comprime respostas HTTP (reduz ~80% do tamanho)
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # Serve arquivos estáticos em produção
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',  # Requerido pelo allauth
    'core.middleware.RateLimitMiddleware',  # Rate limiting
    'core.middleware.PerformanceMonitoringMiddleware',  # Monitoramento de performance do Backend
    'product_analytics.middleware.AnalyticsMiddleware',  # Analytics de Produto (feature flag)
]

ROOT_URLCONF = 'cgbookstore.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.seo_context',  # Context processor para SEO Técnico
            ],
        },
    },
]

WSGI_APPLICATION = 'cgbookstore.wsgi.application'


# Database
# Usar DATABASE_URL do ambiente, ou fallback para SQLite local em desenvolvimento
DATABASES = {
    'default': env.db_url(
        'DATABASE_URL',
        default='sqlite:///' + str(BASE_DIR / 'db.sqlite3')
    )
}
DATABASES['default']['CONN_MAX_AGE'] = 600
DATABASES['default']['CONN_HEALTH_CHECKS'] = True

# Adicionar opções de timeout ao banco de dados (apenas para PostgreSQL)
if DATABASES['default']['ENGINE'] == 'django.db.backends.postgresql':
    # Configuração base para PostgreSQL
    db_options = {
        'connect_timeout': 10,
        # NOTA: statement_timeout removido daqui pois o PgBouncer (Supabase Pooler)
        # em transaction mode não preserva SET entre transações.
        # O timeout é aplicado via signal connection_created em core/signals/cache_signals.py
        'client_encoding': 'UTF8',
    }

    # Verificar se estamos usando Supabase
    db_host = DATABASES['default'].get('HOST', '')
    
    # Detectar se é Supabase (direto ou pooler)
    is_supabase_pooler = 'pooler.supabase.com' in db_host
    is_supabase_direct = 'supabase.co' in db_host and not is_supabase_pooler
    
    if is_supabase_pooler or is_supabase_direct:
        # SSL é obrigatório para Supabase
        db_options['sslmode'] = 'require'

        if is_supabase_pooler:
            # POOLER: Já tem IPv4 nativo, não precisa resolver DNS
            logger.info(f"✅ Detectado Supabase POOLER (Transaction mode): {db_host}")
            logger.info("ℹ️ Pooler tem IPv4 nativo - não precisa resolver DNS")
        else:
            # CONEXÃO DIRETA: Precisa resolver IPv4 manualmente
            logger.info(f"✅ Detectado Supabase conexão DIRETA: {db_host}")
            
            # SOLUÇÃO para Render FREE (sem IPv6):
            # Opção 1: Usuário configura DATABASE_IPV4 com o IP fixo
            # Opção 2: Tentamos resolver DNS para IPv4 (pode falhar)

            manual_ipv4 = env('DATABASE_IPV4', default='')
            if manual_ipv4:
                # Usuário configurou IP manualmente - RECOMENDADO
                logger.info(f"✅ Usando IP IPv4 configurado manualmente: {manual_ipv4}")
                DATABASES['default']['HOST'] = manual_ipv4
                db_options['hostaddr'] = manual_ipv4
            else:
                # Tentar resolver DNS para IPv4 automaticamente
                import socket
                try:
                    logger.info(f"🔍 Tentando resolver {db_host} para IPv4...")

                    # Usar getaddrinfo com AI_ADDRCONFIG para melhor compatibilidade
                    addr_info = socket.getaddrinfo(
                        db_host,
                        None,
                        socket.AF_INET,  # Apenas IPv4
                        socket.SOCK_STREAM,
                        0,  # protocol
                        socket.AI_ADDRCONFIG  # Usar apenas se IPv4 está configurado
                    )

                    if addr_info:
                        ipv4_address = addr_info[0][4][0]
                        logger.info(f"✅ Resolvido {db_host} -> {ipv4_address} (IPv4)")

                        DATABASES['default']['HOST'] = ipv4_address
                        db_options['hostaddr'] = ipv4_address
                    else:
                        logger.warning(f"⚠️ DNS não retornou IPv4 para {db_host}")
                        logger.warning("⚠️ SOLUÇÃO: Configure DATABASE_IPV4 com o IP fixo")

                except (socket.gaierror, OSError) as e:
                    logger.error(f"❌ Falha ao resolver DNS: {e}")
                    logger.error("⚠️ SOLUÇÃO RECOMENDADA:")
                    logger.error("⚠️ Use o POOLER do Supabase ao invés da conexão direta")
                    logger.error("⚠️ Ou configure DATABASE_IPV4 com o IP fixo")
                except Exception as e:
                    logger.error(f"❌ Erro inesperado: {e}")

    DATABASES['default']['OPTIONS'] = db_options
    
    # IMPORTANTE: Desabilitar server-side cursors para compatibilidade com connection pooling
    # Supabase Pooler usa modo "transaction", onde cursors não persistem entre queries
    # Sem isso, ocorre erro: "cursor _django_curs_XXX does not exist"
    DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'] = True
    
    logger.info(f"✅ Configurações PostgreSQL aplicadas: {list(db_options.keys())}")
    logger.info("✅ Server-side cursors desabilitados (compatibilidade com pooling)")


# ==============================================================================
# CACHE CONFIGURATION (Redis)
# ==============================================================================

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': env('REDIS_URL', default='redis://127.0.0.1:6379/1'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'CONNECTION_POOL_KWARGS': {
                'max_connections': 50,
                'retry_on_timeout': True,
            },
            'SOCKET_CONNECT_TIMEOUT': 5,
            'SOCKET_TIMEOUT': 5,
            'IGNORE_EXCEPTIONS': True,  # Fallback se Redis cair
        },
        'KEY_PREFIX': 'cgbookstore',
        'TIMEOUT': env.int('REDIS_CACHE_TIMEOUT', default=300),
    }
}

# Sessões armazenadas no banco de dados (padrão Django - mais confiável)
# Não usar Redis para sessões pois causa problemas quando Redis está indisponível
SESSION_ENGINE = 'django.contrib.sessions.backends.db'

# Nome único do cookie de sessão (evita conflito entre projetos Django)
SESSION_COOKIE_NAME = 'cgbookstore_sessionid'

# Segurança do cookie de sessão
# 'Lax' = cookie é enviado em navegações normais e evita CSRF, mas permite
#          que abas do mesmo navegador compartilhem a sessão (comportamento padrão)
SESSION_COOKIE_SAMESITE = 'Lax'

# Tempo de vida da sessão (2 semanas = padrão Django)
SESSION_COOKIE_AGE = 1209600


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True


# ==============================================================================
# CELERY CONFIGURATION
# ==============================================================================

CELERY_BROKER_URL = env('REDIS_URL', default='redis://127.0.0.1:6379/0')
CELERY_RESULT_BACKEND = env('REDIS_URL', default='redis://127.0.0.1:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60  # 30 minutos
CELERY_RESULT_EXPIRES = 3600  # 1 hora

# Otimização Celery: Usar pool 'solo' em Windows para evitar problemas com threads/processos filhos
CELERY_WORKER_POOL = env('CELERY_WORKER_POOL', default='solo' if os.name == 'nt' else 'prefork')
# Tarefas agendadas (Celery Beat)
from celery.schedules import crontab
CELERY_BEAT_SCHEDULE = {
    'check-expiring-subscriptions-daily': {
        'task': 'finance.check_expiring_subscriptions',
        'schedule': crontab(hour=8, minute=0),  # 8h da manhã
        'options': {'expires': 60 * 60},  # Expira após 1h se não executar
    },
    # News Agent System - Geração automática de notícias com IA
    'generate-daily-news': {
        'task': 'news.generate_daily_news',
        'schedule': crontab(hour=6, minute=0),  # Todo dia às 6h
        'kwargs': {'limit': 5, 'hours_back': 24},
        'options': {'expires': 60 * 60 * 2},  # Expira após 2h
    },
    # Monitoramento - Resumo diário de atividades suspeitas + erros de IA
    'send-monitoring-daily-summary': {
        'task': 'monitoring.send_daily_summary',
        'schedule': crontab(hour=8, minute=30),  # Todo dia às 8h30
        'options': {'expires': 60 * 60},
    },
    # Monitoramento - Re-tentativa de alertas não enviados
    'retry-pending-alerts': {
        'task': 'monitoring.retry_pending_alerts',
        'schedule': crontab(minute='*/15'),  # A cada 15 minutos
        'options': {'expires': 60 * 14},  # Expira antes da próxima execução
    },
}


# Token secreto para endpoints de cron externos (cron-job.org)
# Configure no Render: CRON_SECRET_TOKEN=seu_token_aleatorio_aqui
CRON_SECRET_TOKEN = env('CRON_SECRET_TOKEN', default=None)


# ==============================================================================
# WHATSAPP NOTIFICATIONS (CallMeBot)
# ==============================================================================
# Envio de alertas em tempo real via WhatsApp para o administrador.
#
# SETUP CALLMEBOT (gratuito, 5 minutos):
# 1. Salve o número +34644001121 nos contatos do WhatsApp
# 2. Envie para ele: "I allow callmebot to send me messages"
# 3. Aguarde receber sua API KEY no WhatsApp
# 4. Configure as variáveis abaixo no .env
#
# Número do admin no formato internacional sem + (ex: 5511999998888)
WHATSAPP_ADMIN_NUMBER = env('WHATSAPP_ADMIN_NUMBER', default='')

# API Key recebida do CallMeBot
CALLMEBOT_API_KEY = env('CALLMEBOT_API_KEY', default='')

# ==============================================================================
# MONITORING CONFIGURATION
# ==============================================================================
# Quantidade de mensagens em SPAM_WINDOW_SECONDS para considerar spam
MONITORING_SPAM_THRESHOLD = env.int('MONITORING_SPAM_THRESHOLD', default=5)

# Janela de tempo em segundos para detectar spam
MONITORING_SPAM_WINDOW_SECONDS = env.int('MONITORING_SPAM_WINDOW_SECONDS', default=60)

# Severidade mínima para enviar alerta WhatsApp: 'low', 'medium', 'high', 'critical'
MONITORING_ALERT_MIN_SEVERITY = env('MONITORING_ALERT_MIN_SEVERITY', default='medium')


# ==============================================================================
# PRODUCT ANALYTICS CONFIGURATION
# ==============================================================================
# PROCESSING_MODE:
#   'disabled'     — Nenhum evento rastreado. Zero impacto de performance.
#   'synchronous'  — Gravação síncrona protegida em try/except. Padrão.
#                    Impacto estimado: < 5ms por requisição de página.
#   'celery'       — Gravação assíncrona via Celery (requer worker ativo).
#                    Fallback automático para modo síncrono se broker indisponível.
#
# Configure via variável de ambiente: PRODUCT_ANALYTICS_PROCESSING_MODE
# Não cria dependência obrigatória de nenhum serviço pago adicional.
PRODUCT_ANALYTICS = {
    'PROCESSING_MODE': env(
        'PRODUCT_ANALYTICS_PROCESSING_MODE',
        default='synchronous'
    ),
    # Timeout de inatividade em minutos para encerrar uma sessão
    'SESSION_TIMEOUT_MINUTES': env.int('PRODUCT_ANALYTICS_SESSION_TIMEOUT', default=30),
    # Retenção de ProductEvent e AnalyticsSession em dias (para purge automático na Fase 2)
    'EVENT_RETENTION_DAYS': env.int('PRODUCT_ANALYTICS_EVENT_RETENTION_DAYS', default=90),
    'SESSION_RETENTION_DAYS': env.int('PRODUCT_ANALYTICS_SESSION_RETENTION_DAYS', default=90),
}


# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]

# ==============================================================================
# CONFIGURAÇÃO DE MÍDIA E ARMAZENAMENTO
# ==============================================================================

# Armazenamento local (fallback)
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Controle de uso de Storage
USE_R2_STORAGE = env.bool('USE_R2_STORAGE', default=False)
USE_SUPABASE_STORAGE = env.bool('USE_SUPABASE_STORAGE', default=True)

# Configuração de Storage Backends (Django 4.2+)
if USE_R2_STORAGE:
    AWS_ACCESS_KEY_ID = env('R2_ACCESS_KEY_ID', default='')
    AWS_SECRET_ACCESS_KEY = env('R2_SECRET_ACCESS_KEY', default='')
    AWS_STORAGE_BUCKET_NAME = env('R2_BUCKET_NAME', default='')
    R2_ACCOUNT_ID = env('R2_ACCOUNT_ID', default='')
    AWS_S3_ENDPOINT_URL = f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
    AWS_S3_REGION_NAME = 'auto'  # R2 requer região 'auto'
    AWS_S3_SIGNATURE_VERSION = 's3v4'  # R2 requer assinatura v4 (SigV4)
    AWS_QUERYSTRING_AUTH = env.bool('AWS_QUERYSTRING_AUTH', default=False)
    AWS_S3_FILE_OVERWRITE = False
    AWS_S3_OBJECT_PARAMETERS = {
        'CacheControl': 'public, max-age=31536000, immutable',
    }
    
    AWS_S3_CUSTOM_DOMAIN = env('R2_CUSTOM_DOMAIN', default=None)
    if not AWS_S3_CUSTOM_DOMAIN:
        AWS_S3_CUSTOM_DOMAIN = None
        
    STORAGES = {
        "default": {
            "BACKEND": "core.storage_backends.CloudflareR2MediaStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
    logger.info("✅ Usando Cloudflare R2 Storage para arquivos de mídia")
elif USE_SUPABASE_STORAGE and SUPABASE_URL and SUPABASE_ANON_KEY:
    # Usar Supabase Storage para uploads
    STORAGES = {
        "default": {
            "BACKEND": "core.storage_backends.SupabaseMediaStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
    logger.info("✅ Usando Supabase Storage para arquivos de mídia")
else:
    # Usar armazenamento local (apenas desenvolvimento; no Render o disco é efêmero)
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
    if not DEBUG:
        logger.critical(
            "🚨 STORAGE LOCAL ATIVO EM PRODUÇÃO! Configure USE_R2_STORAGE=True ou "
            "USE_SUPABASE_STORAGE=True + credenciais para evitar perda de mídia no disco efêmero do Render."
        )
    else:
        logger.info("⚠️ Usando armazenamento local para arquivos de mídia (modo DEBUG)")

# Garantir explicitamente que uploads internos do CKEditor 5 usem o mesmo storage remoto padrão
CKEDITOR_5_FILE_STORAGE = STORAGES["default"]["BACKEND"]


# Google Books API Configuration
GOOGLE_BOOKS_API_KEY = env('GOOGLE_BOOKS_API_KEY', default='')

# ==============================================================================
# COMMERCIAL PARTNERS
# ==============================================================================
# Configuração declarativa, indexada pelo slug do AffiliatePartner.
# Exemplo de valor (sem tracking ID):
# {"amazon":{"allowed_domains":["amazon.com.br","www.amazon.com.br"],"tracking_query_param":"tag"}}
#
# O tracking ID continua sendo lido do cadastro administrativo do parceiro.
_partner_commercial_config_raw = env('PARTNER_COMMERCIAL_CONFIG', default='{}')
try:
    PARTNER_COMMERCIAL_CONFIG = json.loads(_partner_commercial_config_raw or '{}')
    if not isinstance(PARTNER_COMMERCIAL_CONFIG, dict):
        PARTNER_COMMERCIAL_CONFIG = {}
except (TypeError, ValueError):
    logger.warning("PARTNER_COMMERCIAL_CONFIG inválido; usando configuração vazia.")
    PARTNER_COMMERCIAL_CONFIG = {}

# Domínios de encurtadores conhecidos. Links encurtados não são destinos finais
# seguros para a allowlist porque podem redirecionar para hosts não verificados.
PARTNER_SHORTENER_DOMAINS = {
    'amzn.to', 'bit.ly', 'buff.ly', 'cutt.ly', 'goo.gl', 'is.gd',
    'ow.ly', 'shorturl.at', 't.co', 'tinyurl.com',
}

# Configurações da API da Amazon Brasil (Programa de Associados)
AMAZON_ASSOCIATE_TAG = env('AMAZON_ASSOCIATE_TAG', default='cgbookstore-20')
AMAZON_ACCESS_KEY = env('AMAZON_ACCESS_KEY', default='')
AMAZON_SECRET_KEY = env('AMAZON_SECRET_KEY', default='')
AMAZON_API_ENABLED = env.bool('AMAZON_API_ENABLED', default=False)
AMAZON_API_MOCK_MODE = env.bool('AMAZON_API_MOCK_MODE', default=True)



# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Redireciona para a home page após o login
LOGIN_REDIRECT_URL = '/'

# Redireciona para a home page após o logout (opcional, já que a LogoutView pode fazer isso)
LOGOUT_REDIRECT_URL = '/'


# ========== SISTEMA DE RECOMENDAÇÕES IA ==========

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',  # Permite login via sessão Django
        # BasicAuthentication removida: envia credenciais em Base64 sem criptografia
    ],
    # Removido DEFAULT_PERMISSION_CLASSES para permitir acesso via sessão
    # Cada view controla suas próprias permissões
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
}

# ==============================================================================
# AI PROVIDER CONFIGURATION
# ==============================================================================
# Escolha o provedor principal das funcionalidades de IA.
# Groq é rápido, mas permanece sujeito às cotas do plano configurado.
AI_PROVIDER = env('AI_PROVIDER', default='groq')

# Ordem de fallback para funcionalidades gerais de IA, sem duplicar chaves.
_ai_fallback_providers_raw = env('AI_FALLBACK_PROVIDERS', default='gemini,groq,openrouter')
AI_FALLBACK_PROVIDERS = [
    provider.strip().lower()
    for provider in _ai_fallback_providers_raw.split(',')
    if provider.strip()
]
AI_RATE_LIMIT_COOLDOWN_SECONDS = env.int(
    'AI_RATE_LIMIT_COOLDOWN_SECONDS',
    default=1200,
)

# Google Gemini AI
GEMINI_API_KEY = env('GEMINI_API_KEY', default='')

# Groq AI (Recomendado - Mais rápido e free tier generoso)
# Crie sua chave em: https://console.groq.com/keys
GROQ_API_KEY = env('GROQ_API_KEY', default='')
GROQ_MODEL_NAME = env('GROQ_MODEL_NAME', default='qwen/qwen3.8-27b')

# OpenRouter AI (Provedor gratuito alternativo)
OPENROUTER_API_KEY = env('OPENROUTER_API_KEY', default='')

# Validação cruzada de IA em tempo real para evitar alucinações
AI_CROSS_VALIDATION_ENABLED = env.bool('AI_CROSS_VALIDATION_ENABLED', default=True)

# Unsplash API (para imagens em posts gerados por IA)
# Criar conta gratuita em: https://unsplash.com/developers
UNSPLASH_ACCESS_KEY = env('UNSPLASH_ACCESS_KEY', default='')

# ==============================================================================
# MERCADO PAGO - MÓDULO FINANCEIRO
# ==============================================================================
MERCADOPAGO_ACCESS_TOKEN = env('MERCADOPAGO_ACCESS_TOKEN', default='')
MERCADOPAGO_PUBLIC_KEY = env('MERCADOPAGO_PUBLIC_KEY', default='')
SITE_URL = env('SITE_URL', default='http://localhost:8000')

# ==============================================================================
# EMAIL CONFIGURATION
# Controlado inteiramente pelas variáveis de ambiente.
# Funciona com qualquer backend SMTP (Brevo, SendGrid, Gmail, etc.)
# ==============================================================================
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='suporte@cgbookstore.com.br')
CONTACT_EMAIL = env('CONTACT_EMAIL', default=DEFAULT_FROM_EMAIL)

# Suporte ao Brevo Web API (mais confiável em ambientes de nuvem como Render Free Tier)
USE_BREVO_API = env.bool('USE_BREVO_API', default=False)

if USE_BREVO_API:
    EMAIL_BACKEND = 'cgbookstore.backends.brevo.BrevoBackend'
    BREVO_API_KEY = env('BREVO_API_KEY', default=env('EMAIL_HOST_PASSWORD', default=''))
else:
    # Backend: controlado pela env var EMAIL_BACKEND
    # Em desenvolvimento sem config: usa console (não tenta conectar SMTP)
    EMAIL_BACKEND = env(
        'EMAIL_BACKEND',
        default='django.core.mail.backends.console.EmailBackend'
    )

# Configurações SMTP (usadas quando EMAIL_BACKEND=smtp.EmailBackend)
EMAIL_HOST = env('EMAIL_HOST', default='smtp-relay.brevo.com')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')

# Configurações de Recomendações
RECOMMENDATIONS_CONFIG = {
    'MIN_INTERACTIONS': 5,  # Mínimo de interações para gerar recomendações personalizadas
    'CACHE_TIMEOUT': 21600,  # Cache de 6 horas para recomendações (evita recálculo pesado)
    'SIMILARITY_CACHE_TIMEOUT': 86400,  # Cache de 24 horas para similaridade
    'MAX_RECOMMENDATIONS': 10,  # Número máximo de recomendações retornadas
    'HYBRID_WEIGHTS': {
        'collaborative': 0.6,  # Peso da filtragem colaborativa
        'content': 0.3,        # Peso da filtragem baseada em conteúdo
        'trending': 0.1,       # Peso dos livros em alta
    },
}

# ==============================================================================
# DJANGO-ALLAUTH CONFIGURATION
# ==============================================================================

# Site ID (requerido pelo allauth)
SITE_ID = 1

# Authentication backends
AUTHENTICATION_BACKENDS = [
    # Backend nativo do Django (username + password)
    'django.contrib.auth.backends.ModelBackend',
    # Backend do allauth (email + password, social)
    'allauth.account.auth_backends.AuthenticationBackend',
]

# ===== NOVO FORMATO (Django-allauth 0.57+) =====
# Métodos de login permitidos: email e username
ACCOUNT_LOGIN_METHODS = {'email', 'username'}

# Campos obrigatórios no cadastro
# email* = obrigatório, username* = obrigatório, password1* e password2* = senhas
ACCOUNT_SIGNUP_FIELDS = ['email*', 'username*', 'password1*', 'password2*']

# Verificação de email: 'optional', 'mandatory', ou 'none'
# 'mandatory' = exige verificação E bloqueia login até confirmar
# 'optional' = envia email de verificação mas permite login
# 'none' = não pede verificação
#
# Em DEV: 'none' para facilitar testes locais
# Em PROD: 'mandatory' exige confirmação do e-mail antes do primeiro login
ACCOUNT_EMAIL_VERIFICATION = 'none' if DEBUG else 'mandatory'
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
SOCIALACCOUNT_EMAIL_VERIFICATION = 'none'

# Impedir que usuários logados acessem páginas de signup/login
ACCOUNT_AUTHENTICATED_LOGIN_REDIRECTS = True

# Não pedir confirmação de email novamente para usuários já autenticados
ACCOUNT_EMAIL_CONFIRMATION_AUTHENTICATED_REDIRECT_URL = LOGIN_REDIRECT_URL

# Permitir usuários registrarem-se
ACCOUNT_SIGNUP_ENABLED = True

# Formulários customizados do Allauth com proteção Anti-Bot
ACCOUNT_FORMS = {
    'signup': 'accounts.forms_signup.CustomSignupForm',
}

# Não permitir emails duplicados
ACCOUNT_UNIQUE_EMAIL = True

# Prevenir enumeração de usuários via email
# True = não revela se email existe (envia email em ambos os casos por segurança)
# Impede que atacantes descubram quais emails estão cadastrados
ACCOUNT_PREVENT_ENUMERATION = True

# Mensagem de confirmação de email
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 3  # Link expira em 3 dias
ACCOUNT_EMAIL_SUBJECT_PREFIX = '[CGBookStore] '

# Redirecionamento após login (já existe, mas allauth usa)
LOGIN_URL = '/accounts/login/'
ACCOUNT_LOGIN_URL = '/accounts/login/'

# Confirmar logout (False = logout direto sem confirmação)
ACCOUNT_LOGOUT_ON_GET = False

# Auto-signup com social account (sem confirmação extra)
SOCIALACCOUNT_AUTO_SIGNUP = True

# Perguntar email se provider não fornecer
SOCIALACCOUNT_QUERY_EMAIL = True

# Conectar accounts existentes por email
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True

# Pular página intermediária e ir direto para OAuth do provider
# True = clique no botão vai direto para Google/Facebook
# False = mostra página "Continuar" antes (padrão)
SOCIALACCOUNT_LOGIN_ON_GET = True

# Configuração dos providers sociais (Google e Facebook)
# Credenciais serão carregadas do .env
GOOGLE_CLIENT_ID = env('GOOGLE_CLIENT_ID', default='')
GOOGLE_CLIENT_SECRET = env('GOOGLE_CLIENT_SECRET', default='')
FACEBOOK_APP_ID = env('FACEBOOK_APP_ID', default='')
FACEBOOK_APP_SECRET = env('FACEBOOK_APP_SECRET', default='')

SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'SCOPE': [
            'profile',
            'email',
        ],
        'AUTH_PARAMS': {
            'access_type': 'online',
        },
        # APP configuration removed - use database SocialApp instead
        # 'APP': {
        #     'client_id': GOOGLE_CLIENT_ID,
        #     'secret': GOOGLE_CLIENT_SECRET,
        #     'key': ''
        # }
    },
    'facebook': {
        'METHOD': 'oauth2',
        'SCOPE': ['email', 'public_profile'],
        'AUTH_PARAMS': {'auth_type': 'reauthenticate'},
        'INIT_PARAMS': {'cookie': True},
        'FIELDS': [
            'id',
            'email',
            'name',
            'first_name',
            'last_name',
            'verified',
            'locale',
            'timezone',
            'link',
            'gender',
            'updated_time',
        ],
        'EXCHANGE_TOKEN': True,
        'VERIFIED_EMAIL': False,
        'VERSION': 'v18.0',
        # APP configuration removed - use database SocialApp instead
        # 'APP': {
        #     'client_id': FACEBOOK_APP_ID,
        #     'secret': FACEBOOK_APP_SECRET,
        #     'key': ''
        # }
    }
}

# Adapters customizados
ACCOUNT_ADAPTER = 'accounts.adapters.CustomAccountAdapter'
SOCIALACCOUNT_ADAPTER = 'accounts.adapters.CustomSocialAccountAdapter'

# ==============================================================================
# CONFIGURAÇÕES DE SEGURANÇA PARA PRODUÇÃO
# ==============================================================================

if not DEBUG:
    # HTTPS/SSL
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

    # HSTS (HTTP Strict Transport Security)
    SECURE_HSTS_SECONDS = 31536000  # 1 ano
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

    # Outras configurações de segurança
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'

    # WhiteNoise para arquivos estáticos
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ==============================================================================
# LOGGING CONFIGURATION
# ==============================================================================

import re
import logging

class Bot404Filter(logging.Filter):
    """
    Filtro de log para silenciar avisos de 404 (Not Found) gerados por varreduras de bots.
    """
    BOT_URL_PATTERNS = [
        re.compile(r'/wp-', re.IGNORECASE),
        re.compile(r'xmlrpc\.php', re.IGNORECASE),
        re.compile(r'\.php', re.IGNORECASE),
        re.compile(r'/ads\.txt', re.IGNORECASE),
        re.compile(r'/robots\.txt', re.IGNORECASE),
        re.compile(r'/\.env', re.IGNORECASE),
        re.compile(r'/\.git', re.IGNORECASE),
        re.compile(r'/wp-includes/', re.IGNORECASE),
        re.compile(r'/wp-admin/', re.IGNORECASE),
        re.compile(r'/wp-content/', re.IGNORECASE),
    ]

    def filter(self, record):
        if record.levelno == logging.WARNING:
            msg = record.getMessage()
            if "Not Found:" in msg:
                for pattern in self.BOT_URL_PATTERNS:
                    if pattern.search(msg):
                        return False
        return True

# Django BrokenLinkEmailsMiddleware settings
IGNORABLE_404_URLS = [
    re.compile(r'^/wp-'),
    re.compile(r'^/xmlrpc\.php'),
    re.compile(r'\.php$'),
    re.compile(r'^/ads\.txt$'),
    re.compile(r'^/robots\.txt$'),
    re.compile(r'^/\.env'),
    re.compile(r'^/\.git'),
]

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'filters': {
        'ignore_bot_404s': {
            '()': 'cgbookstore.settings.Bot404Filter',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
            'filters': ['ignore_bot_404s'],
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': env('DJANGO_LOG_LEVEL', default='INFO'),
            'propagate': False,
        },
    },
}

# ==============================================================================
# CKEDITOR 5 CONFIGURATION
# ==============================================================================

CKEDITOR_5_FILE_UPLOAD_PERMISSION = "authenticated"

# ==============================================================================
# LIMITES DE UPLOAD EM MEMÓRIA (proteção contra OOM em instâncias 512MB)
# Arquivos maiores que 512KB são gravados em disco temporário em vez de heap RAM.
# ==============================================================================
FILE_UPLOAD_MAX_MEMORY_SIZE = env.int('FILE_UPLOAD_MAX_MEMORY_SIZE', default=512 * 1024)
DATA_UPLOAD_MAX_MEMORY_SIZE = env.int('DATA_UPLOAD_MAX_MEMORY_SIZE', default=10 * 1024 * 1024)

CKEDITOR_5_CONFIGS = {
    'default': {
        'toolbar': [
            'heading', '|',
            'bold', 'italic', 'underline', 'strikethrough', '|',
            'link', 'bulletedList', 'numberedList', '|',
            'blockQuote', 'insertTable', '|',
            'imageUpload', 'mediaEmbed', '|',
            'undo', 'redo'
        ],
        'language': 'pt-br',
        'height': '400px',
        'width': '100%',
    },
    'extends': {
        'blockToolbar': [
            'paragraph', 'heading1', 'heading2', 'heading3', '|',
            'bulletedList', 'numberedList', '|',
            'blockQuote',
        ],
        'toolbar': [
            'heading', '|',
            'outdent', 'indent', '|',
            'bold', 'italic', 'underline', 'strikethrough', 'subscript', 'superscript', 'highlight', '|',
            'link', 'imageUpload', 'mediaEmbed', 'insertTable', 'blockQuote', 'codeBlock', '|',
            'bulletedList', 'numberedList', 'todoList', '|',
            'fontSize', 'fontColor', 'fontBackgroundColor', '|',
            'alignment', '|',
            'removeFormat', 'sourceEditing'
        ],
        'language': 'pt-br',
        'height': '500px',
        'width': '100%',
        'image': {
            'toolbar': [
                'toggleImageCaption',
                'imageTextAlternative',
                '|',
                'imageStyle:inline',
                'imageStyle:block',
                'imageStyle:side',
            ],
        },
        'htmlSupport': {
            'allow': [
                {
                    'name': 'figure',
                    'classes': True,
                    'styles': True,
                },
                {
                    'name': 'figcaption',
                    'classes': True,
                    'styles': True,
                },
                {
                    'name': 'img',
                    'attributes': ['src', 'alt', 'width', 'height', 'loading'],
                    'classes': True,
                    'styles': True,
                },
            ],
        },
        'mediaEmbed': {
            'previewsInData': True,
        },
    },
}
