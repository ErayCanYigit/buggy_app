"""
Infrastructure Log Simulator — Nginx & Postgres Canlı Log Üretici
=================================================================
Altyapı servisleri (nginx, postgres) için gerçek zamanlı log üretir.
Vektör gömmelerini (message_vector) hesaplayarak ES'e atar.

Sıklık: Her 45 saniyede bir 1 log.
"""

import os
import sys
import random
import threading
import time
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from elasticsearch import Elasticsearch
from config.settings import ES_HOST, ES_USER, ES_PASSWORD, ES_LOG_INDEX

_embedding_model_instance = None

def _get_embedding_model():
    global _embedding_model_instance
    if _embedding_model_instance is None:
        from agents.dsl_builder import embedding_model
        _embedding_model_instance = embedding_model
    return _embedding_model_instance

es = Elasticsearch(ES_HOST, basic_auth=(ES_USER, ES_PASSWORD), verify_certs=False)

NGINX_LOG_POOL = [
    ("ERROR", "403 Forbidden: client IP 192.168.1.105 attempted unauthorized access to /admin/config"),
    ("CRITICAL", "502 Bad Gateway: connect() failed (111: Connection refused) while connecting to upstream 10.0.0.12:8080"),
    ("ERROR", "504 Gateway Timeout: upstream timed out after 30s for POST /api/v1/checkout"),
    ("INFO", "GET /api/v1/health 200 OK - 2ms"),
    ("INFO", "GET /static/css/style.css 200 OK - 1ms"),
]

POSTGRES_LOG_POOL = [
    ("ERROR", "ERROR: deadlock detected - Process 4812 waits for ShareLock on transaction 88102"),
    ("CRITICAL", "CRITICAL: FATAL: remaining connection slots are reserved for non-replication superuser connections (200/200)"),
    ("WARN", "WARNING: statement timeout triggered on slow query SELECT * FROM orders WHERE status='pending'"),
    ("INFO", "checkpoint complete: wrote 1520 buffers (9.4%), 0 WAL file(s) added"),
]


def log_to_es(service: str, severity: str, message: str, ip: str = "10.0.0.1"):
    try:
        model = _get_embedding_model()
        vector = model.encode(message).tolist()
        doc = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": service,
            "severity": severity,
            "ip_address": ip,
            "message": message,
            "message_vector": vector,
        }
        es.index(index=ES_LOG_INDEX, document=doc)
        print(f"  [INFRA LOG] [{service}] [{severity}] {message[:70]}...")
    except Exception as e:
        print(f"  [INFRA LOG HATASI] {e}")


def run_infra_simulator():
    print("\n[+] Nginx & Postgres Canlı Altyapı Simülatörü Başlatıldı (45s periyot)")
    while True:
        try:
            target_service = random.choice(["nginx", "postgres"])
            if target_service == "nginx":
                severity, msg = random.choice(NGINX_LOG_POOL)
                ip = random.choice(["192.168.1.105", "10.0.0.25", "172.16.0.12"])
                log_to_es("nginx", severity, msg, ip)
            else:
                severity, msg = random.choice(POSTGRES_LOG_POOL)
                ip = random.choice(["10.0.0.5", "10.0.0.6"])
                log_to_es("postgres", severity, msg, ip)
        except Exception as e:
            print(f"  [INFRA SIM HATA] {e}")

        time.sleep(45)


if __name__ == "__main__":
    run_infra_simulator()
