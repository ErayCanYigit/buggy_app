"""
Smoke Test — Auth Service
==========================
auth-service (port 5053) otomatik doğrulama betiği.
"""

import sys
import argparse
import requests

def test_auth(base_url: str) -> bool:
    try:
        r1 = requests.get(f"{base_url}/api/auth/health", timeout=5)
        if r1.status_code != 200:
            return False
        r2 = requests.post(f"{base_url}/api/auth/login", json={"username": "test"}, timeout=5)
        if r2.status_code != 200:
            return False
        return True
    except Exception:
        return False

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5053)
    parser.add_argument("--host", type=str, default="127.0.0.1")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if test_auth(url):
        print("✅ Auth Service Smoke Test Passed!")
        sys.exit(0)
    else:
        print("❌ Auth Service Smoke Test Failed!")
        sys.exit(1)
