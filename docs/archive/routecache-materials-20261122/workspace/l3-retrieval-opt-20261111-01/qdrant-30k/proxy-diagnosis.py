"""Inspect local urllib proxy selection without opening any URL/socket."""
import inspect
import json
import os
from pathlib import Path
import sys
import urllib.request
from urllib.parse import urlsplit

OUT = Path(__file__).resolve().parent


def safe_proxy(value):
    if not value:
        return None
    url = urlsplit(value if "://" in value else "http://"+value)
    return {"scheme": url.scheme, "host": url.hostname, "port": url.port, "credentials_present": bool(url.username or url.password)}


proxies = urllib.request.getproxies()
environment = urllib.request.getproxies_environment()
bypassed = urllib.request.proxy_bypass("127.0.0.1:28333")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
source = inspect.getsource(urllib.request.ProxyHandler.proxy_open)
result = {"python": sys.version, "network_requests": 0,
          "environment_proxy_keys": sorted(environment),
          "effective_proxy_keys": sorted(proxies),
          "effective_http_proxy": safe_proxy(proxies.get("http")),
          "environment_http_proxy": safe_proxy(environment.get("http")),
          "no_proxy_present": bool(proxies.get("no")), "loopback_proxy_bypassed_now": bypassed,
          "default_proxy_path_selected_now": bool(proxies.get("http")) and not bypassed,
          "stdlib_proxy_open_checks_proxy_bypass": "proxy_bypass(req.host)" in source,
          "explicit_empty_proxy_handler_proxy_maps": [getattr(handler, "proxies", {}) for handler in opener.handlers if isinstance(handler, urllib.request.ProxyHandler)],
          "failed_attempt_limit": "Old failed request did not preserve effective socket peer/proxy config; current proxy state cannot uniquely prove its cause.",
          "microbench_helper": "Uses http.client.HTTPConnection/HTTPSConnection directly; does not use urllib environment/Windows proxy resolution."}
(OUT/"proxy-diagnosis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=True, indent=2))
