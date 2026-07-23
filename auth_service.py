"""
Auth Service — Kimlik Doğrulama Mikroservisi (Port 5053)
=========================================================
Sistemdeki auth-service mikroservisini simüle eder.
Loglarını Elasticsearch'e (system_logs_v2) atar.

Hatalar:
  1. /api/auth/validate-token → ValueError (geçersiz base64 token string dönüşüm hatası)
  2. /api/auth/hash-password  → TypeError (bytes + str birleştirme hatası)
  3. /api/auth/health         → 200 OK
"""

import os
import sys
import traceback
import random
import threading
import time
from datetime import datetime, timezone
from flask import Flask, jsonify, request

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

app = Flask(__name__)
es = Elasticsearch(ES_HOST, basic_auth=(ES_USER, ES_PASSWORD), verify_certs=False)

SERVICE_NAME = "auth-service"
APP_PORT = 5053


def _log_to_es(severity: str, message: str, ip_address: str = "10.0.1.15"):
    """Elasticsearch'e yapılandırılmış log kaydı atar (vektörlü - arkaplanda)."""
    def _worker():
        try:
            model = _get_embedding_model()
            vector = model.encode(message).tolist()
            doc = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "service": SERVICE_NAME,
                "severity": severity,
                "ip_address": ip_address,
                "message": message,
                "message_vector": vector,
            }
            es.index(index=ES_LOG_INDEX, document=doc)
        except Exception as e:
            print(f"  [ES LOG HATASI - AUTH] {e}")

    threading.Thread(target=_worker, daemon=True).start()


def _format_error_with_trace(e: Exception) -> str:
    tb = traceback.format_exc()
    tb_lines = traceback.extract_tb(e.__traceback__)
    if tb_lines:
        last_frame = tb_lines[-1]
        file_info = f"[File: {os.path.basename(last_frame.filename)}, Line: {last_frame.lineno}, Function: {last_frame.name}]"
    else:
        file_info = "[File: unknown]"
    return f"{file_info} {type(e).__name__}: {e} | Traceback: {tb.strip()}"


@app.route("/api/auth/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": SERVICE_NAME, "timestamp": datetime.now().isoformat()}), 200


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    username = data.get("username", "admin")
    return jsonify({"token": f"jwt-token-{username}-9982", "status": "authenticated"}), 200


@app.route("/api/auth/validate-token", methods=["POST"])
def validate_token():
    """
    Token doğrulama endpoint'i.
    BUG: token_version string "v2.0" int()'e çevrilmeye çalışılır -> ValueError!
    """
    data = request.get_json() or {}
    token_ver = data.get("token_version", "v2.0")

    try:
        # BUG: int("v2.0") = ValueError!
        version_num = int(token_ver)
        return jsonify({"valid": True, "version": version_num}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA - AUTH] validate-token: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/auth/hash-password", methods=["POST"])
def hash_password():
    """
    Parola hashleme endpoint'i.
    BUG: salt bytes (b'salt123') ile password str ("pass123") birleştirmesi = TypeError!
    """
    data = request.get_json() or {}
    password = data.get("password", "secret123")

    try:
        salt = b"salt_key_99"
        # BUG: bytes + str = TypeError!
        combined = salt + password
        return jsonify({"hash": f"hash-{len(combined)}"}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("CRITICAL", error_msg)
        print(f"  [HATA - AUTH] hash-password: {e}")
        return jsonify({"error": str(e)}), 500


def _traffic_simulator():
    import requests as req
    time.sleep(5)
    base_url = f"http://127.0.0.1:{APP_PORT}"
    while True:
        try:
            scenario = random.choice(["login_ok", "validate_fail", "hash_fail", "health_ok"])
            if scenario == "login_ok":
                req.post(f"{base_url}/api/auth/login", json={"username": "user1"}, timeout=5)
            elif scenario == "validate_fail":
                req.post(f"{base_url}/api/auth/validate-token", json={"token_version": "v2.0"}, timeout=5)
            elif scenario == "hash_fail":
                req.post(f"{base_url}/api/auth/hash-password", json={"password": "my_pass"}, timeout=5)
            elif scenario == "health_ok":
                req.get(f"{base_url}/api/auth/health", timeout=5)
        except Exception:
            pass
        time.sleep(60)


if __name__ == "__main__":
    print(f"  🔐 Auth Service v1.0 running on port {APP_PORT}")
    threading.Thread(target=_traffic_simulator, daemon=True).start()
    app.run(host="0.0.0.0", port=APP_PORT, debug=False)
