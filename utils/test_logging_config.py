"""Test-specific logging configuration.

Provides environment-specific logging levels and formats for tests.
"""

import logging
import logging.config
import os
from pathlib import Path
import yaml


def get_log_level() -> str:
    """Get log level from environment."""
    env = os.getenv('TEST_ENV', 'dev')
    log_level = os.getenv('LOG_LEVEL')
    
    if log_level:
        return log_level.upper()
    
    # Environment-specific defaults
    env_levels = {
        'dev': 'DEBUG',
        'staging': 'INFO',
        'prod': 'WARNING'
    }
    
    return env_levels.get(env, 'INFO')


def setup_test_logging():
    """Setup logging configuration for tests."""
    log_level = get_log_level()
    log_file = os.getenv('LOG_FILE', 'test_execution.log')
    log_dir = Path('logs')
    log_dir.mkdir(exist_ok=True)
    
    config = {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'detailed': {
                'format': '%(asctime)s [%(levelname)-8s] [%(name)-20s] [%(correlation_id)s] %(message)s',
                'datefmt': '%Y-%m-%d %H:%M:%S'
            },
            'simple': {
                'format': '%(levelname)-8s %(name)-20s: %(message)s'
            },
            'json': {
                '()': 'utils.enhanced_logging.StructuredFormatter',
            }
        },
        'filters': {
            'correlation_id': {
                '()': 'utils.enhanced_logging.CorrelationIDFilter'
            }
        },
        'handlers': {
            'console': {
                'class': 'logging.StreamHandler',
                'level': log_level,
                'formatter': 'simple',
                'stream': 'ext://sys.stdout'
            },
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'level': 'DEBUG',
                'formatter': 'detailed',
                'filename': str(log_dir / log_file),
                'maxBytes': 10485760,  # 10MB
                'backupCount': 5,
                'filters': ['correlation_id']
            },
            'json_file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'level': 'DEBUG',
                'formatter': 'json',
                'filename': str(log_dir / 'test_execution.json'),
                'maxBytes': 10485760,
                'backupCount': 5,
                'filters': ['correlation_id']
            }
        },
        'loggers': {
            '': {  # Root logger
                'level': log_level,
                'handlers': ['console', 'file', 'json_file']
            },
            'urllib3': {
                'level': 'WARNING'
            },
            'requests': {
                'level': 'WARNING'
            },
            'openai': {
                'level': 'INFO'
            },
            'agents': {
                'level': log_level,
                'propagate': True
            },
            'utils': {
                'level': log_level,
                'propagate': True
            }
        }
    }
    
    logging.config.dictConfig(config)
    
    logger = logging.getLogger(__name__)
    logger.info(f"Test logging configured with level: {log_level}")
    logger.info(f"Test environment: {os.getenv('TEST_ENV', 'dev')}")


# Auto-configure on import
if not os.getenv('SKIP_LOG_SETUP'):
    setup_test_logging()
