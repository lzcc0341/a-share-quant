#!/bin/bash
cd "$(dirname "$0")"
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
exec python3.11 -m uvicorn app:app --host 0.0.0.0 --port 8899
