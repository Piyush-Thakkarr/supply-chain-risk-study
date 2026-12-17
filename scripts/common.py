"""Shared helpers: HTTP, deps.dev lookups, Scorecard cache."""
import json, os, threading, urllib.request, urllib.error, urllib.parse

q = urllib.parse.quote
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache")
os.makedirs(CACHE, exist_ok=True)


def get(url, data=None, timeout=20):
    """GET, or POST when data is given. Returns (status, parsed json or None)."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    if data is not None:
        req.data = json.dumps(data).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return type(e).__name__, str(e)[:120]


def default_version(system, pkg):
    """The registry's current release.

    deps.dev does NOT return versions in release order, so versions[-1] is wrong:
    it gave Go pseudo-versions and three.js 0.77.1. Take the one flagged isDefault.
    """
    s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(pkg, safe='')}")
    if s != 200 or not d:
        return None
    for v in d.get("versions", []):
        if v.get("isDefault"):
            return v["versionKey"]["version"]
    return None


def version_projects(system, name, version):
    """Repositories a package version maps back to."""
    s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/"
               f"{q(name, safe='')}/versions/{q(version, safe='')}")
    return [p["projectKey"]["id"] for p in (d or {}).get("relatedProjects", [])] if s == 200 else []


_lock = threading.Lock()
_proj_cache = {}


def proj_scorecard(pid):
    """OpenSSF Scorecard for a project id like github.com/foo/bar, cached in memory."""
    with _lock:
        if pid in _proj_cache:
            return _proj_cache[pid]
    s, d = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
    sc = (d or {}).get("scorecard") or {}
    out = {"project": pid, "score": sc.get("overallScore"), "stars": (d or {}).get("starsCount"),
           "checks": {c["name"]: c["score"] for c in sc.get("checks", [])} if sc else {}}
    with _lock:
        _proj_cache[pid] = out
    return out
