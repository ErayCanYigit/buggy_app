"""
Kurban Uygulama (Buggy App) — Kasıtlı Hatalı Mikroservis
==========================================================
Bu uygulama, Code-Fix Agent'ın test edilmesi için kasıtlı
hatalar barındıran bir Flask API'dir.

Loglarını Elasticsearch'e (system_logs_v2 index'ine) atar.
Böylece mevcut 20.000+ log havuzuyla iç içe çalışır.

Hatalar:
  1. /api/calculate-discount  → ZeroDivisionError (quantity=0)
  2. /api/process-payment     → TypeError (string + int)
  3. /api/get-user-profile    → KeyError (eksik alan erişimi)
  4. /api/health              → Her zaman çalışır (smoke test için)

Kullanım:
  python3 buggy_app.py
  # Port 5052'de çalışır
"""

import os
import sys
import traceback
import random
import threading
import time
from datetime import datetime, timezone
from flask import Flask, jsonify, request

# Proje kökünü PYTHONPATH'e ekle (ES bağlantısı için)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from elasticsearch import Elasticsearch
from config.settings import ES_HOST, ES_USER, ES_PASSWORD, ES_LOG_INDEX

from agents.dsl_builder import embedding_model

# ---------------------------------------------------------------------------
# Flask Uygulaması
# ---------------------------------------------------------------------------
app = Flask(__name__)

# ES bağlantısı (log atmak için)
es = Elasticsearch(ES_HOST, basic_auth=(ES_USER, ES_PASSWORD), verify_certs=False)

SERVICE_NAME = "payment-api"
APP_PORT = 5052


def _log_to_es(severity: str, message: str, ip_address: str = "10.0.0.50"):
    """Elasticsearch'e yapılandırılmış log kaydı atar (vektör dahil)."""
    try:
        vector = embedding_model.encode(message).tolist()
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
        print(f"  [ES LOG HATASI] {e}")
        print(f"  [ES LOG HATASI] {e}")


def _format_error_with_trace(e: Exception) -> str:
    """
    Hata mesajını stack trace ile birlikte formatlar.
    Code-Fix Agent'ın dosya/satır bilgisini çıkarabilmesi için
    tam traceback bilgisini içerir.
    """
    tb = traceback.format_exc()
    # Stack trace'ten dosya ve satır bilgisini çıkar
    tb_lines = traceback.extract_tb(e.__traceback__)
    if tb_lines:
        last_frame = tb_lines[-1]
        file_info = f"[File: {os.path.basename(last_frame.filename)}, Line: {last_frame.lineno}, Function: {last_frame.name}]"
    else:
        file_info = "[File: unknown]"

    return f"{file_info} {type(e).__name__}: {e} | Traceback: {tb.strip()}"


# ===========================================================================
# API ENDPOINT'LERİ
# ===========================================================================

@app.route("/api/health", methods=["GET"])
def health():
    """Sağlık kontrolü — her zaman çalışır."""
    return jsonify({
        "status": "healthy",
        "service": SERVICE_NAME,
        "timestamp": datetime.now().isoformat()
    }), 200


@app.route("/api/calculate-discount", methods=["POST"])
def calculate_discount():
    """
    İndirim hesaplama endpoint'i.

    BUG: quantity 0 olduğunda ZeroDivisionError (quantity=0)
    Doğru davranış: quantity 0 ise indirim 0 olmalı.
    """
    data = request.get_json() or {}
    total_price = data.get("total_price", 100)
    quantity = data.get("quantity", 0)

    try:
        # BUG: quantity 0 olduğunda ZeroDivisionError!
        if quantity == 0:
            unit_price = 0
            discount = 0
        else:
            unit_price = total_price / quantity
            discount = unit_price * 0.1
        return jsonify({
            "unit_price": unit_price,
            "discount": discount,
            "final_price": total_price - discount
        }), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA] calculate-discount: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/process-payment", methods=["POST"])
def process_payment():
    """
    Ödeme işleme endpoint'i.

    BUG: order_id string, amount int — birleştirme hatası (TypeError).
    Doğru davranış: f-string veya str() kullanılmalı.
    """
    data = request.get_json() or {}
    order_id = data.get("order_id", "ORD-1001")
    amount = data.get("amount", 250)

    try:
        # BUG: string + int = TypeError!
        confirmation = f"Payment confirmed: {order_id} - Amount: {amount}"
        return jsonify({"confirmation": confirmation}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("CRITICAL", error_msg)
        print(f"  [HATA] process-payment: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/get-user-profile", methods=["GET"])
def get_user_profile():
    """
    Kullanıcı profili getirme endpoint'i.

    BUG: 'email' anahtarı sözlükte yok — KeyError fırlatır.
    Doğru davranış: .get() kullanılmalı veya 'email' alanı eklenmeli.
    """
    user_id = request.args.get("user_id", "U-5001")

    try:
        # Simüle edilmiş veritabanı kaydı — 'email' alanı eksik!
        user_data = {
            "user_id": user_id,
            "name": "Test User",
            "role": "customer",
            # BUG: 'email' alanı burada yok!
        }

        # BUG: Olmayan 'email' anahtarına erişim = KeyError!
        profile = {
            "id": user_data.get("user_id"),
            "name": user_data.get("name"),
            "email": user_data.get("email", "example@email.com"),
            "role": user_data.get("role"),
        }
        return jsonify(profile), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA] get-user-profile: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/apply-coupon", methods=["POST"])
def apply_coupon():
    """
    Kupon kodu uygulama endpoint'i (payment-api).

    Doğru davranış: len() kontrolü yapılmalı veya var olan indeks okunmalı.
    """
    data = request.get_json() or {}
    coupon_code = data.get("coupon_code", "SUMMER2026")

    try:
        active_coupons = ["SUMMER2026", "WELCOME10"]
        # Kontrol etmeden direkt indexe erişim = IndexError! 
        # Kontrolü yapalım:
        if len(active_coupons) > 3:
            featured_coupon = active_coupons[3]
        else:
            featured_coupon = None  # Veya default bir değer atayabilirsiniz
        return jsonify({"applied": True, "code": coupon_code, "featured": featured_coupon}), 200
    except IndexError as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA] apply-coupon: {e}")
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA] apply-coupon: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/calculate-installment", methods=["POST"])
def calculate_installment():
    """
    Taksit/Komisyon hesaplama endpoint'i (payment-api).

    BUG: user_tier None geldiğinde .upper() çağrısı = AttributeError!
    Doğru davranış: user_tier if user_tier else "STANDARD" şeklinde null-check yapılmalı.
    """
    data = request.get_json() or {}
    amount = data.get("amount", 1000)
    user_tier = data.get("user_tier", None)

    try:
        # BUG: None.upper() = AttributeError!
        tier_code = user_tier.upper()
        fee_rate = 0.02 if tier_code == "VIP" else 0.05
        return jsonify({"amount": amount, "fee": amount * fee_rate, "tier": tier_code}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("ERROR", error_msg)
        print(f"  [HATA] calculate-installment: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate-receipt", methods=["POST"])
def generate_receipt():
    """
    Dekont/Makbuz oluşturma endpoint'i (payment-api).

    BUG: Metinsel tutar int("invalid_amount") dönüşüm hatası = ValueError!
    Doğru davranış: try/except int dönüşümü veya try_parse_int helper yazılmalı.
    """
    data = request.get_json() or {}
    raw_amount = data.get("raw_amount", "invalid_amount")

    try:
        # BUG: int("invalid_amount") = ValueError!
        amount_val = int(raw_amount)
        return jsonify({"receipt_id": "REC-9910", "amount": amount_val}), 200
    except Exception as e:
        error_msg = _format_error_with_trace(e)
        _log_to_es("CRITICAL", error_msg)
        print(f"  [HATA] generate-receipt: {e}")
        return jsonify({"error": str(e)}), 500


# ===========================================================================
# OTOMATİK TRAFİK SİMÜLATÖRÜ
# ===========================================================================

def _traffic_simulator():
    """
    Arka planda çalışarak rastgele endpoint'lere istek atar.
    Hem başarılı hem hatalı istekler üretir, böylece
    Elasticsearch'e canlı log akışı sağlanır.
    """
    import requests

    base_url = f"http://127.0.0.1:{APP_PORT}"
    fake_ips = [
        "192.168.1.100", "10.0.0.50", "172.16.0.8",
        "203.0.113.42", "198.51.100.17", "10.0.2.15"
    ]

    time.sleep(3)  # Sunucunun ayağa kalkmasını bekle
    print("\n[+] Trafik simülatörü başlatıldı (her 15 saniyede bir istek)")

    while True:
        try:
            scenario = random.choice([
                "discount_fail",
                "payment_fail",
                "profile_fail",
                "coupon_fail",
                "installment_fail",
                "receipt_fail",
                "health_check",
            ])

            if scenario == "discount_fail":
                requests.post(f"{base_url}/api/calculate-discount",
                              json={"total_price": 500, "quantity": 0}, timeout=5)
            elif scenario == "payment_fail":
                requests.post(f"{base_url}/api/process-payment",
                              json={"order_id": "ORD-2045", "amount": 750}, timeout=5)
            elif scenario == "profile_fail":
                requests.get(f"{base_url}/api/get-user-profile?user_id=U-5001", timeout=5)
            elif scenario == "coupon_fail":
                requests.post(f"{base_url}/api/apply-coupon",
                              json={"coupon_code": "SUMMER2026"}, timeout=5)
            elif scenario == "installment_fail":
                requests.post(f"{base_url}/api/calculate-installment",
                              json={"amount": 1200}, timeout=5)
            elif scenario == "receipt_fail":
                requests.post(f"{base_url}/api/generate-receipt",
                              json={"raw_amount": "invalid_price"}, timeout=5)
            elif scenario == "health_check":
                requests.get(f"{base_url}/api/health", timeout=5)

        except Exception as e:
            print(f"  [Simülatör Hatası] {e}")

        time.sleep(15)


# ===========================================================================
# UYGULAMA BAŞLATICI
# ===========================================================================

if __name__ == "__main__":
    print(f"\n{'='*60}")
    print(f"  🐛 Kurban Uygulama (Buggy App) v1.0")
    print(f"  Servis: {SERVICE_NAME}")
    print(f"  Port:   {APP_PORT}")
    print(f"  ES:     {ES_LOG_INDEX}")
    print(f"{'='*60}\n")

    # Trafik simülatörünü arka planda başlat
    simulator_thread = threading.Thread(target=_traffic_simulator, daemon=True)
    simulator_thread.start()

    app.run(host="0.0.0.0", port=APP_PORT, debug=False)