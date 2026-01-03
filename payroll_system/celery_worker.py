#!/usr/bin/env python
"""
Celery worker entry point
"""
import os
from app import create_app
from app.celery_config import make_celery

# Create Flask app
app = create_app()

# Create Celery app
celery = make_celery(app)

if __name__ == '__main__':
    # Start Celery worker
    celery.worker_main(['worker', '--loglevel=info'])