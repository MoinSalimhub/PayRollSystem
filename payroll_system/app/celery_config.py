from celery import Celery
from flask import Flask
import os

def make_celery(app=None):
    """
    Create and configure Celery instance
    """
    app = app or create_app()
    
    celery = Celery(
        app.import_name,
        backend=app.config.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0'),
        broker=app.config.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
    )
    
    celery.conf.update(app.config)
    
    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    
    celery.Task = ContextTask
    return celery

# Default configuration for Celery
class CeleryConfig:
    # Redis configuration
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
    
    # Task settings
    CELERY_TASK_SERIALIZER = 'json'
    CELERY_RESULT_SERIALIZER = 'json'
    CELERY_ACCEPT_CONTENT = ['json']
    CELERY_TIMEZONE = 'UTC'
    CELERY_ENABLE_UTC = True
    
    # Worker settings
    CELERY_WORKER_MAX_TASKS_PER_CHILD = 1000
    CELERY_WORKER_PREFETCH_MULTIPLIER = 1
    
    # Task routes
    CELERY_TASK_ROUTES = {
        'app.tasks.process_payroll': {'queue': 'payroll'},
        'app.tasks.generate_report': {'queue': 'reports'},
        'app.tasks.send_email': {'queue': 'email'},
        'app.tasks.import_data': {'queue': 'import'},
    }
    
    # Task time limits
    CELERY_TASK_TIME_LIMIT = 1800  # 30 minutes
    CELERY_TASK_SOFT_TIME_LIMIT = 1500  # 25 minutes
    
    # Retry settings
    CELERY_TASK_ACKS_LATE = True
    CELERY_TASK_REJECT_ON_WORKER_LOST = True