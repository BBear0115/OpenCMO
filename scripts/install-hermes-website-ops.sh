#!/usr/bin/env bash
set -euo pipefail
usage(){ cat <<'HELP'
Usage: install-hermes-website-ops.sh --host HOST --user USER --domain DOMAIN --bridge-token TOKEN [--ssh-key KEY] [--website-repo URL] [--website-root /srv/site] [--opencmo-url URL] [--dry-run]
Installs Hermes, a generic website-cli bridge, systemd service, and prints OpenCMO env values for a new server.
HELP
}
HOST= USER=root DOMAIN= TOKEN= SSH_KEY= WEBSITE_REPO= WEBSITE_ROOT=/srv/website OPENCMO_URL=http://127.0.0.1:8080 DRY_RUN=0
while [[ $# -gt 0 ]]; do case "$1" in
  --host) HOST=$2; shift 2;; --user) USER=$2; shift 2;; --domain) DOMAIN=$2; shift 2;; --bridge-token) TOKEN=$2; shift 2;; --ssh-key) SSH_KEY=$2; shift 2;;
  --website-repo) WEBSITE_REPO=$2; shift 2;; --website-root) WEBSITE_ROOT=$2; shift 2;; --opencmo-url) OPENCMO_URL=$2; shift 2;; --dry-run) DRY_RUN=1; shift;; -h|--help) usage; exit 0;; *) echo "unknown arg: $1" >&2; usage; exit 2;; esac; done
[[ -n "$HOST" && -n "$USER" && -n "$DOMAIN" && -n "$TOKEN" ]] || { usage; exit 2; }
SSH=(ssh); [[ -n "$SSH_KEY" ]] && SSH+=(-i "$SSH_KEY"); SSH+=("$USER@$HOST")
run(){ echo "+ $*"; [[ $DRY_RUN == 1 ]] || "${SSH[@]}" "$@"; }
remote_script=$(cat <<'REMOTE'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y git curl python3 python3-venv python3-pip nginx ca-certificates
mkdir -p /usr/local/lib /etc/website-ops-bridge
if [[ ! -d /usr/local/lib/hermes-agent/.git ]]; then git clone https://github.com/study8677/hermes-agent.git /usr/local/lib/hermes-agent; else git -C /usr/local/lib/hermes-agent pull --ff-only; fi
if [[ -x /usr/local/lib/hermes-agent/setup-hermes.sh ]]; then /usr/local/lib/hermes-agent/setup-hermes.sh || true; fi
ln -sf /usr/local/lib/hermes-agent/hermes /usr/local/bin/hermes 2>/dev/null || true
if [[ -n "${WEBSITE_REPO:-}" ]]; then mkdir -p "$(dirname "$WEBSITE_ROOT")"; if [[ -d "$WEBSITE_ROOT/.git" ]]; then git -C "$WEBSITE_ROOT" pull --ff-only; else git clone "$WEBSITE_REPO" "$WEBSITE_ROOT"; fi; fi
if [[ -x "$WEBSITE_ROOT/website-cli" ]]; then ln -sf "$WEBSITE_ROOT/website-cli" /usr/local/bin/website-cli; elif [[ -x "$WEBSITE_ROOT/scripts/website-cli" ]]; then ln -sf "$WEBSITE_ROOT/scripts/website-cli" /usr/local/bin/website-cli; elif ! command -v website-cli >/dev/null; then echo "website-cli not found in $WEBSITE_ROOT" >&2; exit 3; fi
cat > /usr/local/bin/website-ops-bridge <<'PY'
#!/usr/bin/env python3
import json, os, subprocess, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
TOKEN=os.environ.get('WEBSITE_OPS_TOKEN') or open(os.environ.get('WEBSITE_OPS_TOKEN_FILE','/etc/website-ops-bridge/token')).read().strip()
def call(args):
    t=time.time(); p=subprocess.run(args, text=True, capture_output=True)
    return {'ok':p.returncode==0,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'duration_ms':int((time.time()-t)*1000)}
class H(BaseHTTPRequestHandler):
    def out(self, code, body): self.send_response(code); self.send_header('content-type','application/json'); self.end_headers(); self.wfile.write(json.dumps(body,ensure_ascii=False).encode())
    def auth(self): return self.headers.get('authorization','') == 'Bearer '+TOKEN
    def do_GET(self): self.out(200, {'ok': True} if self.path=='/health' else {'ok':False,'error':'not found'})
    def do_POST(self):
        if not self.auth(): return self.out(401, {'ok':False,'error':'unauthorized'})
        n=int(self.headers.get('content-length','0') or 0); body=json.loads(self.rfile.read(n) or b'{}'); action=body.get('action','health_check'); args=['website-cli','--json',action]
        for k,v in (body.get('payload') or {}).items(): args += [f'--{k.replace("_","-")}', str(v)]
        self.out(200, {'ok': True, 'result': call(args)})
ThreadingHTTPServer((os.environ.get('WEBSITE_OPS_BRIDGE_HOST','0.0.0.0'), int(os.environ.get('WEBSITE_OPS_BRIDGE_PORT','8976'))), H).serve_forever()
PY
chmod +x /usr/local/bin/website-ops-bridge
echo "$TOKEN" > /etc/website-ops-bridge/token; chmod 600 /etc/website-ops-bridge/token
cat > /etc/systemd/system/website-ops-bridge.service <<UNIT
[Unit]
Description=Website Ops Bridge
After=network-online.target
[Service]
Environment=WEBSITE_OPS_TOKEN_FILE=/etc/website-ops-bridge/token
ExecStart=/usr/local/bin/website-ops-bridge
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable --now website-ops-bridge
curl -fsS http://127.0.0.1:8976/health
REMOTE
)
run "WEBSITE_REPO='$WEBSITE_REPO' WEBSITE_ROOT='$WEBSITE_ROOT' TOKEN='$TOKEN' bash -s" <<< "$remote_script"
cat <<OUT
Set in OpenCMO for this website project:
WEBSITE_OPS_ENABLED=true
WEBSITE_OPS_SITE=https://$DOMAIN
WEBSITE_OPS_BRIDGE_URL=http://$HOST:8976
WEBSITE_OPS_BRIDGE_TOKEN=***masked***
WEBSITE_OPS_HERMES_AGENT=hermes
OPENCMP_URL=$OPENCMO_URL
OUT
