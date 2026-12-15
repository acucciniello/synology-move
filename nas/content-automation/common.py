"""Shared helpers: config, logging, state, Notion + Synology API (stdlib only, runs on DSM's Python 3)."""
import json, logging, os, re, ssl, subprocess, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_config():
    path = Path(os.environ.get("CONTENT_AUTOMATION_CONFIG", HERE / "config.json"))
    cfg = json.loads(path.read_text())
    # Secrets come from a .env file next to the scripts (never commit it).
    env_file = HERE / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))
    return cfg


def setup_logging(cfg):
    Path(cfg["log_file"]).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(cfg["log_file"]), logging.StreamHandler()],
    )
    return logging.getLogger("content")


def load_state(cfg):
    p = Path(cfg["state_file"])
    return json.loads(p.read_text()) if p.exists() else {}


def save_state(cfg, state):
    p = Path(cfg["state_file"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(p)


def safe_name(name, limit=80):
    """Make a Notion title safe as a folder name on SMB/macOS/Windows."""
    name = re.sub(r"https?://\S+", lambda m: m.group(0).rstrip("/").rsplit("/", 1)[-1], name or "Untitled")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .") or "Untitled"
    return name[:limit].rstrip(" .")


def http_json(method, url, headers=None, body=None, insecure=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    ctx = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        return json.loads(r.read().decode())


class Notion:
    API = "https://api.notion.com/v1"

    def __init__(self, token):
        self.h = {
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        }

    def query(self, database_id, body):
        out, cursor = [], None
        while True:
            b = dict(body)
            if cursor:
                b["start_cursor"] = cursor
            r = http_json("POST", f"{self.API}/databases/{database_id}/query", self.h, b)
            out += r["results"]
            if not r.get("has_more"):
                return out
            cursor = r["next_cursor"]

    def set_url(self, page_id, prop, url, assign_to=None):
        props = {prop: {"url": url}}
        if assign_to:  # same as the Zap's "Assigned To: Antonio"
            props["Assigned To"] = {"people": [{"object": "user", "id": assign_to}]}
        http_json("PATCH", f"{self.API}/pages/{page_id}", self.h, {"properties": props})


class Synology:
    """Tiny DSM Web API client, used only to create read-only share links."""

    def __init__(self, base, user, password):
        self.base = base.rstrip("/")
        q = urllib.parse.urlencode({
            "api": "SYNO.API.Auth", "version": 6, "method": "login",
            "account": user, "passwd": password, "session": "FileStation", "format": "sid",
        })
        r = http_json("GET", f"{self.base}/webapi/auth.cgi?{q}", insecure=True)
        if not r.get("success"):
            raise RuntimeError(f"DSM login failed: {r}")
        self.sid = r["data"]["sid"]

    def share_link(self, share_path):
        """share_path is the DSM path, e.g. /Content/Videos/2026-12-15 - Foo/Raw Footage."""
        q = urllib.parse.urlencode({
            "api": "SYNO.FileStation.Sharing", "version": 3, "method": "create",
            "path": json.dumps([share_path]), "_sid": self.sid,
        })
        r = http_json("GET", f"{self.base}/webapi/entry.cgi?{q}", insecure=True)
        if not r.get("success"):
            raise RuntimeError(f"Share link failed: {r}")
        return r["data"]["links"][0]["url"]


SYNOWEBAPI = "/usr/syno/bin/synowebapi"


def _first_json(text):
    i = text.find("{")
    return json.loads(text[i:]) if i >= 0 else None


class LocalSynology:
    """Create share links by calling DSM's own WebAPI CLI as root. No password needed.
    Works because the Task Scheduler job runs as root on the NAS itself."""

    def __init__(self, log):
        if not os.path.exists(SYNOWEBAPI):
            raise RuntimeError(f"{SYNOWEBAPI} not found")
        self.log = log

    def share_link(self, share_path):
        last = None
        for path_arg in (json.dumps([share_path]), json.dumps(share_path)):
            cmd = [SYNOWEBAPI, "--exec", "api=SYNO.FileStation.Sharing", "method=create",
                   "version=3", f"path={path_arg}"]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            out = (r.stdout or "") + (r.stderr or "")
            try:
                j = _first_json(out)
            except ValueError:
                j = None
            if j and j.get("success"):
                return j["data"]["links"][0]["url"]
            last = out.strip()[:500]
        raise RuntimeError(f"synowebapi share failed: {last}")


class AnyLinker:
    """Try the password-free local method first, then the HTTP login method."""

    def __init__(self, linkers, log):
        self.linkers, self.log = linkers, log

    def share_link(self, share_path):
        errors = []
        for l in self.linkers:
            try:
                return l.share_link(share_path)
            except Exception as e:
                errors.append(f"{type(l).__name__}: {e}")
        raise RuntimeError(" | ".join(errors))
