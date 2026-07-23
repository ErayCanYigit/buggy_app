"""
User Service — Kullanıcı Yönetimi Mikroservisi (Port 5054)
===========================================================
Sistemdeki user-service mikroservisini simüle eder.
Loglarını Elasticsearch'e (system_logs_v2) atar.

Hatalar:
  1. /api/user/update-address → AttributeError (missing_city.lower() hatası)
  2. /api/user/list-permissions → IndexError (liste sınırını aşma hatası)
  3. /api/user/health → 200 OK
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

SERVICE_NAME = "user-service"
APP_PORT = 5054


def _log_to_es(severity: str, message: str, ip_address: str = "10.0.2.20"):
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
            print(f"  [ES LOG HATASI - USER] {e}")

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


@app.route("/api/user/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": SERVICE_NAME, "timestamp": datetime.now().isoformat()}), 200


@app.route("/api/user/get-details", methods=["GET"])
def get_details():
    user_id = request.args.get("user_id", "U-100")
    return jsonify({"user_id": user_id, "status": "active", "plan": "enterprise"}), 200


@app.route("/api/user/update-address", methods=["POST"])
def update_address():
    """
    Adres güncelleme endpoint'i.
    BUG: city None iken city.lower() çağrılır -> AttributeError!
    """
    data = request.get_json() or {}
    city = data.get("city", None)  # None gelir

    try:
        # BUG: None.lower() = AttributeError!
        city_clean = city.lower()
        return jsonify({"success": True, "city": city_clean}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA - USER] update-address: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/user/list-permissions", methods=["GET"])
def list_permissions():
    """
    Yetki listeleme endpoint'i.
    BUG: permissions listesinde 2 eleman varken 5. elemana erişim = IndexError!
    """
    try:
        perms = ["read", "write"]
        # BUG: IndexError! 5. eleman yok!
        admin_perm = perms[5]
        return jsonify({"permissions": perms, "admin": admin_perm}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA - USER] list-permissions: {e}")
        return jsonify({"error": str(e)}), 500


def _traffic_simulator():
    import requests as req
    time.sleep(5)
    base_url = f"http://127.0.0.1:{APP_PORT}"
    while True:
        try:
            scenario = random.choice(["get_ok", "address_fail", "perm_fail", "health_ok"])
            if scenario == "get_ok":
                req.get(f"{base_url}/api/user/get-details?user_id=U-100", timeout=5)
            elif scenario == "address_fail":
                req.post(f"{base_url}/api/user/update-address", json={}, timeout=5)
            elif scenario == "perm_fail":
                req.get(f"{base_url}/api/user/list-permissions", timeout=5)
            elif scenario == "health_ok":
                req.get(f"{base_url}/api/user/health", timeout=5)
        except Exception:
            pass
        time.sleep(60)


if __name__ == "__main__":
    print(f"  👤 User Service v1.0 running on port {APP_PORT}")
    threading.Thread(target=_traffic_simulator, daemon=True).start()
    app.run(host="0.0.0.0", port=APP_PORT, debug=False)
