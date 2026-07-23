"""
Smoke Test — User Service
==========================
user-service (port 5054) otomatik doğrulama betiği.
"""

import sys
import argparse
import requests

def test_user(base_url: str) -> bool:
    try:
        r1 = requests.get(f"{base_url}/api/user/health", timeout=5)
        if r1.status_code != 200:
            return False
        r2 = requests.get(f"{base_url}/api/user/get-details?user_id=U-100", timeout=5)
        if r2.status_code != 200:
            return False
        return True
    except Exception:
        return False

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5054)
    parser.add_argument("--host", type=str, default="127.0.0.1")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if test_user(url):
        print("✅ User Service Smoke Test Passed!")
        sys.exit(0)
    else:
        print("❌ User Service Smoke Test Failed!")
        sys.exit(1)
