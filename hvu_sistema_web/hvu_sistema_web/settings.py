"""
Configurações do projeto hvu_sistema_web (Django 6.1).

Os valores sensíveis ou que mudam entre ambientes são lidos de variáveis de
ambiente (veja `.env.example` na raiz do repositório). Sem nenhuma variável
definida, o projeto roda em modo de desenvolvimento usando o MySQL local.

https://docs.djangoproject.com/en/6.1/topics/settings/
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def env_bool(nome, padrao=False):
    valor = os.environ.get(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {'1', 'true', 'sim', 'yes', 'on'}


def env_lista(nome, padrao=''):
    return [item.strip() for item in os.environ.get(nome, padrao).split(',') if item.strip()]


# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Segurança
# https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

DEBUG = env_bool('DJANGO_DEBUG', padrao=True)

_CHAVE_DESENVOLVIMENTO = 'django-insecure-k*%(@h8%^&86i3x%_^7!t)4@*kjz$*t7_oil)!8ua20j4b^d!%'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', _CHAVE_DESENVOLVIMENTO)
if not DEBUG and SECRET_KEY == _CHAVE_DESENVOLVIMENTO:
    raise ImproperlyConfigured('Defina DJANGO_SECRET_KEY ao rodar com DJANGO_DEBUG desligado.')

ALLOWED_HOSTS = env_lista('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')
CSRF_TRUSTED_ORIGINS = env_lista('DJANGO_CSRF_TRUSTED_ORIGINS')

# Produção (RNF02): HTTPS obrigatório, cookies só por HTTPS e HSTS. Ligado automaticamente com DEBUG desligado.
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool('DJANGO_SECURE_SSL_REDIRECT', padrao=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('DJANGO_HSTS_SUBDOMINIOS', padrao=False)
    SECURE_HSTS_PRELOAD = False
    # Subdomínios e preload ficam desligados de propósito: nem todo *.uema.br é servido por HTTPS.
    SILENCED_SYSTEM_CHECKS = ['security.W021'] + ([] if SECURE_HSTS_INCLUDE_SUBDOMAINS else ['security.W005'])
    SECURE_REFERRER_POLICY = 'same-origin'
    # Atrás de proxy reverso (nginx) que termina o HTTPS e envia X-Forwarded-Proto
    if env_bool('DJANGO_ATRAS_DE_PROXY'):
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = 'DENY'


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
    'contas',
    'auditoria',
    'cadastros',
    'recepcao',
    'triagem',
    'clinico',
    'internacao',
    'vacinacao',
    'escalas',
    'portal',
    'relatorios',
    'pesquisa',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'auditoria.contexto.AuditoriaMiddleware',  # RF24: identifica o autor das alterações
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'hvu_sistema_web.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.menu',
            ],
        },
    },
]

WSGI_APPLICATION = 'hvu_sistema_web.wsgi.application'


# Banco de dados: MySQL (padrão). SQLite disponível com DB_ENGINE=sqlite para testes rápidos.
# O Django 6.1 exige MySQL 8.4+ ou MariaDB 10.11+ e o driver mysqlclient.
# https://docs.djangoproject.com/en/6.1/ref/databases/#mysql-notes

DB_ENGINE = os.environ.get('DB_ENGINE', 'mysql').strip().lower()

if DB_ENGINE == 'mysql':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.environ.get('DB_NAME', 'hvu'),
            'USER': os.environ.get('DB_USER', 'hvu'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
            'PORT': os.environ.get('DB_PORT', '3306'),
            'CONN_MAX_AGE': 60,
            'OPTIONS': {
                'charset': 'utf8mb4',
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            },
            'TEST': {
                'CHARSET': 'utf8mb4',
                'COLLATION': 'utf8mb4_unicode_ci',
            },
        }
    }
elif DB_ENGINE == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    raise ImproperlyConfigured(f'DB_ENGINE inválido: {DB_ENGINE!r}. Use "mysql" ou "sqlite".')


# Autenticação (RF01, RNF07)

AUTH_USER_MODEL = 'contas.Usuario'

AUTHENTICATION_BACKENDS = ['contas.backends.BloqueioModelBackend']

LOGIN_URL = 'contas:login'
LOGIN_REDIRECT_URL = 'core:inicio'
LOGOUT_REDIRECT_URL = 'contas:login'

# Bloqueio temporário após tentativas de login inválidas
LOGIN_MAX_TENTATIVAS = 5
LOGIN_BLOQUEIO_MINUTOS = 15

# Horário de atendimento ao público (RN01) e duração da consulta (RF06)
HVU_HORA_INICIO = '07:30'
HVU_HORA_FIM = '17:00'
HVU_INICIO_TARDE = '12:00'
HVU_DURACAO_CONSULTA_MINUTOS = 30

# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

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


# Sessão
# RNF07 – encerrar a sessão após 30 minutos de inatividade
SESSION_COOKIE_AGE = 1800  # 30 minutos, em segundos
SESSION_SAVE_EVERY_REQUEST = True  # cada ação do usuário reinicia a contagem


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

# RNF16 – interface em português do Brasil, datas dd/mm/aaaa e horário local (UTC−3)
LANGUAGE_CODE = 'pt-br'

TIME_ZONE = 'America/Fortaleza'

USE_I18N = True

USE_TZ = True

FORMAT_MODULE_PATH = ['hvu_sistema_web.formats']


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Anexos de exames (RF11). Não são servidos publicamente: o download passa por uma view
# que confere o perfil e registra o acesso na auditoria (LGPD).
MEDIA_ROOT = Path(os.environ.get('DJANGO_MEDIA_ROOT', BASE_DIR / 'media'))
MEDIA_URL = '/arquivos/'
HVU_TAMANHO_MAXIMO_ANEXO_MB = 10

# E-mail (RF20): ver MAILERS mais abaixo.
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'HVU/UEMA <nao-responda@localhost>')
# Endereço público do sistema, usado nos links dos e-mails
HVU_URL_BASE = os.environ.get('HVU_URL_BASE', 'http://localhost:8000')


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

# Sem EMAIL_HOST, as mensagens aparecem no console (desenvolvimento).
if os.environ.get('EMAIL_HOST'):
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'OPTIONS': {
                'host': os.environ['EMAIL_HOST'],
                'port': int(os.environ.get('EMAIL_PORT', '587')),
                'username': os.environ.get('EMAIL_HOST_USER', ''),
                'password': os.environ.get('EMAIL_HOST_PASSWORD', ''),
                'use_tls': os.environ.get('EMAIL_USE_TLS', 'true').lower() in {'1', 'true', 'sim', 'yes'},
                'timeout': 10,
            },
        },
    }
else:
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.console.EmailBackend',
        },
    }


# Registro de erros (RNF12): avisos e erros vão para a saída padrão, coletada pelo serviço (systemd/docker).
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'padrao': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'padrao'}},
    'root': {'handlers': ['console'], 'level': os.environ.get('DJANGO_LOG_LEVEL', 'WARNING')},
}
