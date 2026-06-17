"""
测试配置 - 使用 SQLite 内存数据库
"""
from thesis_selection.settings import *

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

MIDDLEWARE = [
    m for m in MIDDLEWARE if 'whitenoise' not in m
]

STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'WARNING',
        },
        'selections': {
            'handlers': ['console'],
            'level': 'INFO',
        },
    },
}
