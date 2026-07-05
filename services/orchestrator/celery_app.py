import orch  # noqa: F401  — runs orch/bootstrap.py side effect, must import before `settings`

from celery import Celery
from settings import get_settings

_settings = get_settings()
celery_app = Celery(broker=_settings.redis_url, backend=_settings.redis_url)

import tasks  # noqa: E402,F401  — registers @celery_app.task-decorated functions
