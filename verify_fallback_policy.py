"""Offline acceptance for policy eligibility and quota consumption."""
import json
from pathlib import Path
import tempfile
from contextlib import closing
import sqlite3
from fallback_policy import choose_fallback, FREE_MODELS, LOCAL_MODEL

gemini, nim, router = FREE_MODELS
now = 100000
policy = {"gemini":{"enabled": True, "tpm": 200000, "models":{"gemini-3.5-flash-lite":{"rpm":15,"daily":500}}},
          "openrouter_free":{"enabled":True,"free_only":True,"rpm":20,"daily":50},
          "nvidia_nim":{"enabled":True,"rpm":40}}
safe = {"model": gemini, "messages":[{"role":"user","content":"Reply OK"}],"max_tokens":64,"stream":True}
checks = {}
with tempfile.TemporaryDirectory(prefix="phase1c-routing-") as temp:
    db = Path(temp) / "quota.db"
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("CREATE TABLE usage(scope TEXT, timestamp REAL, tokens INTEGER)")
    health = {m:{"verified_free": True, "unavailable_until":0, "latency_ms": ms}
              for m,ms in ((gemini, 100),(nim,200),(router,400))}
    opts = dict(protocol="messages",primary=gemini,request=safe,reserved_input_tokens=300,
                policy=policy,quota_db=db.resolve(),health=health,now=now)
    def run(**override):
        return choose_fallback(**(opts|override))
    checks["fastest_eligible"] = run() == (nim,)
    checks["native_excluded"] = run(protocol="gemini") == ()
    checks["tools_excluded"] = run(request={**safe,"tools":[{"name":"fixture"}]}) == ()
    checks["image_excluded"] = run(request={**safe,"messages":[{"role":"user","content":[{"type":"image"}]}]}) == ()
    checks["cross_origin_history_excluded"] = run(request={**safe,"messages":[*safe["messages"], {"role":"assistant","content":"a"}]}) == ()
    checks["unknown_primary_excluded"] = run(primary="anthropic/unapproved") == ()
    checks["context_budget"] = run(reserved_input_tokens=12001) == ()
    checks["unverified_cost_excluded"] = run(health={m:{**v,"verified_free":False} for m,v in health.items()}) == ()
    checks["cooldown"] = run(health={**health,nim:{**health[nim],"unavailable_until":now+1}}) == (router,)
    with closing(sqlite3.connect(db)) as c, c:
        c.executemany("INSERT INTO usage VALUES (?, ?, ?)", [("nvidia_nim",now-1,10)] * 40)
    checks["minute_capacity"] = run() == (router,)
    with closing(sqlite3.connect(db)) as c, c:
        c.executemany("INSERT INTO usage VALUES (?, ?, ?)", [("openrouter_free",now-600,10)] * 50)
    checks["all_capped_refuses"] = run() == ()
    local = {"verified_free": True, "local_only": True, "destination": "http://127.0.0.1:11434",
             "unavailable_until":0, "latency_ms":1000}
    checks["verified_local_candidate"] = run(health={**health,LOCAL_MODEL:local}) == (LOCAL_MODEL,)
    checks["nonlocal_endpoint_rejected"] = run(health={**health,LOCAL_MODEL:{**local,"destination":"https://ollama.com/v1"}}) == ()
    checks["local_context_budget"] = run(health={**health,LOCAL_MODEL:local},reserved_input_tokens=3580) == ()
    with closing(sqlite3.connect(db)) as c:
        checks["no_quota_write"] = c.execute("SELECT count(*) FROM usage").fetchone()[0] == 90
assert all(checks.values()), checks
out = {"checks":checks,"provider_calls":0,"production_configuration_modified":False}
print(json.dumps(out))
