"""Gunicorn settings for running inside a container."""

import multiprocessing
import os

bind = "0.0.0.0:8000"
workers = int(os.getenv("WEB_CONCURRENCY", min(multiprocessing.cpu_count() * 2 + 1, 4)))
threads = int(os.getenv("WEB_THREADS", "2"))
timeout = 30
graceful_timeout = 20          # finish in-flight requests on SIGTERM (docker stop)
keepalive = 5
accesslog = None               # the app writes its own JSON request logs
errorlog = "-"                 # stderr, collected by Docker
worker_tmp_dir = "/dev/shm"    # works with a read-only root filesystem
