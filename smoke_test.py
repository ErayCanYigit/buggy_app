"""
Smoke Test — Kurban Uygulamanın Otomatik Doğrulama Betiği
==========================================================
Code-Fix Agent bir düzeltme uyguladıktan sonra, bu script
otomatik olarak çalıştırılır ve uygulamanın gerçekten
düzelip düzelmediğini test eder.

"Log kesildi = düzeldi" yanılgısına düşmemek için
her endpoint'e istek atıp response'u doğrular.

Kullanım:
  python3 smoke_test.py              # Varsayılan: localhost:5052
  python3 smoke_test.py --port 5052  # Özel port

Çıktı:
  Tüm testler geçerse → exit code 0 (başarılı)
  Herhangi biri patlarsa → exit code 1 (başarısız)
"""

import sys
import json
import argparse
import requests

DEFAULT_BASE_URL = "http://127.0.0.1:5052"


def test_health(base_url: str) -> dict:
    """Sağlık endpoint'ini test eder."""
    try:
        resp = requests.get(f"{base_url}/api/health", timeout=5)
        if resp.status_code != 200:
            return {"test": "health", "passed": False, "reason": f"Status {resp.status_code}"}
        data = resp.json()
        if "status" not in data or data["status"] != "healthy":
            return {"test": "health", "passed": False, "reason": f"Unexpected response: {data}"}
        return {"test": "health", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "health", "passed": False, "reason": str(e)}


def test_calculate_discount(base_url: str) -> dict:
    """
    İndirim hesaplama endpoint'ini test eder.
    
    Test 1: Normal değerlerle çalışmalı (quantity > 0)
    Test 2: quantity=0 ile çağrıldığında 500 değil, tutarlı bir cevap dönmeli
    """
    # Test 1: Normal istek
    try:
        resp = requests.post(
            f"{base_url}/api/calculate-discount",
            json={"total_price": 500, "quantity": 5},
            timeout=5
        )
        if resp.status_code != 200:
            return {"test": "calculate-discount (normal)", "passed": False,
                    "reason": f"Normal istek başarısız: Status {resp.status_code}"}
        data = resp.json()
        if "unit_price" not in data or "discount" not in data:
            return {"test": "calculate-discount (normal)", "passed": False,
                    "reason": f"Eksik alanlar: {data}"}
    except Exception as e:
        return {"test": "calculate-discount (normal)", "passed": False, "reason": str(e)}

    # Test 2: Edge case — quantity=0 artık 500 vermemeli
    try:
        resp = requests.post(
            f"{base_url}/api/calculate-discount",
            json={"total_price": 500, "quantity": 0},
            timeout=5
        )
        if resp.status_code == 500:
            return {"test": "calculate-discount (edge:qty=0)", "passed": False,
                    "reason": "quantity=0 hâlâ 500 Internal Server Error veriyor — BUG DEVAM EDİYOR"}
        data = resp.json()
        if "error" in data and "ZeroDivision" in str(data.get("error", "")):
            return {"test": "calculate-discount (edge:qty=0)", "passed": False,
                    "reason": "ZeroDivisionError hâlâ fırlatılıyor"}
        return {"test": "calculate-discount", "passed": True, "reason": "OK — normal ve edge case geçti"}
    except Exception as e:
        return {"test": "calculate-discount (edge)", "passed": False, "reason": str(e)}


def test_process_payment(base_url: str) -> dict:
    """
    Ödeme işleme endpoint'ini test eder.
    
    amount hem int hem string olarak gönderildiğinde 
    500 hatası vermemeli.
    """
    try:
        # amount = int ile test (eski bug: TypeError)
        resp = requests.post(
            f"{base_url}/api/process-payment",
            json={"order_id": "ORD-TEST-001", "amount": 250},
            timeout=5
        )
        if resp.status_code == 500:
            return {"test": "process-payment (int amount)", "passed": False,
                    "reason": "amount=int hâlâ 500 veriyor — TypeError BUG DEVAM EDİYOR"}
        data = resp.json()
        if "confirmation" not in data:
            return {"test": "process-payment", "passed": False,
                    "reason": f"'confirmation' alanı eksik: {data}"}

        # Confirmation mesajı anlamlı mı?
        conf = data["confirmation"]
        if "ORD-TEST-001" not in conf or "250" not in conf:
            return {"test": "process-payment", "passed": False,
                    "reason": f"Confirmation mesajı beklenen bilgileri içermiyor: {conf}"}

        return {"test": "process-payment", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "process-payment", "passed": False, "reason": str(e)}


def test_get_user_profile(base_url: str) -> dict:
    """
    Kullanıcı profili endpoint'ini test eder.
    
    /api/get-user-profile?user_id=U-5001 çağrıldığında
    200 dönmeli ve 'email' alanı olmalı.
    """
    try:
        resp = requests.get(
            f"{base_url}/api/get-user-profile?user_id=U-5001",
            timeout=5
        )
        if resp.status_code == 500:
            return {"test": "get-user-profile", "passed": False,
                    "reason": "Hâlâ 500 veriyor — KeyError BUG DEVAM EDİYOR"}
        data = resp.json()
        required_fields = ["id", "name", "email", "role"]
        for field in required_fields:
            if field not in data:
                return {"test": "get-user-profile", "passed": False,
                        "reason": f"'{field}' alanı response'da eksik"}
        return {"test": "get-user-profile", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "get-user-profile", "passed": False, "reason": str(e)}


def test_apply_coupon(base_url: str) -> dict:
    try:
        resp = requests.post(f"{base_url}/api/apply-coupon", json={"coupon_code": "SUMMER2026"}, timeout=5)
        if resp.status_code == 500:
            return {"test": "apply-coupon", "passed": False, "reason": "IndexError — 500 veriyor"}
        return {"test": "apply-coupon", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "apply-coupon", "passed": False, "reason": str(e)}

def test_calculate_installment(base_url: str) -> dict:
    try:
        resp = requests.post(f"{base_url}/api/calculate-installment", json={"amount": 1000}, timeout=5)
        if resp.status_code == 500:
            return {"test": "calculate-installment", "passed": False, "reason": "AttributeError — 500 veriyor"}
        return {"test": "calculate-installment", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "calculate-installment", "passed": False, "reason": str(e)}

def test_generate_receipt(base_url: str) -> dict:
    try:
        resp = requests.post(f"{base_url}/api/generate-receipt", json={"raw_amount": "1000"}, timeout=5)
        if resp.status_code == 500:
            return {"test": "generate-receipt", "passed": False, "reason": "ValueError — 500 veriyor"}
        return {"test": "generate-receipt", "passed": True, "reason": "OK"}
    except Exception as e:
        return {"test": "generate-receipt", "passed": False, "reason": str(e)}


def run_all_tests(base_url: str) -> dict:
    """Tüm testleri çalıştırır ve sonuçları döner."""
    results = []
    results.append(test_health(base_url))
    results.append(test_calculate_discount(base_url))
    results.append(test_process_payment(base_url))
    results.append(test_get_user_profile(base_url))
    results.append(test_apply_coupon(base_url))
    results.append(test_calculate_installment(base_url))
    results.append(test_generate_receipt(base_url))

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])
    all_passed = failed == 0

    return {
        "all_passed": all_passed,
        "passed_count": passed,
        "failed_count": failed,
        "total": len(results),
        "details": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Kurban Uygulama Smoke Test")
    parser.add_argument("--port", type=int, default=5052, help="Uygulama portu")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Uygulama host")
    args = parser.parse_args()

    base_url = f"http://{args.host}:{args.port}"

    print(f"\n{'='*60}")
    print(f"  🧪 Smoke Test Başlatılıyor...")
    print(f"  Hedef: {base_url}")
    print(f"{'='*60}\n")

    sonuc = run_all_tests(base_url)

    for detail in sonuc["details"]:
        emoji = "✅" if detail["passed"] else "❌"
        print(f"  {emoji} {detail['test']}: {detail['reason']}")

    print(f"\n{'-'*60}")
    print(f"  📊 Sonuç: {sonuc['passed_count']}/{sonuc['total']} test geçti")

    if sonuc["all_passed"]:
        print("  ✅ TÜM TESTLER BAŞARILI — Uygulama sağlıklı!")
        sys.exit(0)
    else:
        print(f"  ❌ {sonuc['failed_count']} TEST BAŞARISIZ — Hatalar devam ediyor!")
        sys.exit(1)
