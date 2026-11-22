"""Adapt only the isolated seed-prime HTTP request, leaving the native benchmark intact."""

PROTOCOLS = {"historical": "historical-seed-no-authorization-v1",
             "matched": "seed-native-bearer-identity-v1"}


def campaign_source(source, protocol):
    if protocol == "historical":
        return source
    if protocol != "matched":
        raise ValueError("unknown seed protocol")
    substitutions = (
        ("def request(url,body=None,method=None,timeout=10):",
         "def request(url,body=None,method=None,timeout=10,headers=None):"),
        ("headers={'Content-Type':'application/json'},method=method)",
         "headers={'Content-Type':'application/json', **(headers or {})},method=method)"),
        ("status,raw=request('http://127.0.0.1:28093/v1/chat/completions',payload,timeout=240)",
         "status,raw=request('http://127.0.0.1:28093/v1/chat/completions',payload,timeout=240,"
         "headers={'Authorization':'Bearer '+os.environ['RC_BENCH_KEY']})"),
    )
    for old, new in substitutions:
        if source.count(old) != 1:
            raise ValueError("upstream campaign seed request changed")
        source = source.replace(old, new)
    return source
