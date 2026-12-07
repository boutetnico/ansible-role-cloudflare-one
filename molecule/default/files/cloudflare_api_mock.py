"""In-memory stand-in for the Cloudflare API endpoints the role calls."""

import json
import re
import sys
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = sys.argv[2]
PREFIX = re.compile(r"^/client/v4/accounts/[0-9a-f]{32}/")

state = {
    "access/organizations": {
        "auth_domain": "random-name-1234.cloudflareaccess.com",
        "created_at": "2026-01-01T00:00:00Z",
        "name": "random-name-1234.cloudflareaccess.com",
        "session_duration": "8h",
        "service_token_inactivity": {
            "enabled": False,
            "inactivity_threshold_days": None,
            "action": None,
        },
    },
    "gateway/logging": {
        "redact_pii": False,
        "settings_by_rule_type": {
            kind: {"log_all": True, "log_blocks": False}
            for kind in ("dns", "http", "l4")
        },
    },
    "access/identity_providers": [{"id": str(uuid.uuid4()), "type": "cloudflare"}],
    "access/policies": [
        {
            "id": "drifted-policy",
            "name": "Team members",
            "decision": "bypass",
            "include": [{"email_domain": {"domain": "example.com"}}],
        }
    ],
    "access/apps": [
        {
            "id": "existing-app",
            "type": "warp",
            "name": "Warp Login App",
            "allowed_idps": [],
            "auto_redirect_to_identity": False,
            "policies": [],
            "session_duration": "720h",
            "custom_deny_url": None,
        }
    ],
    "devices/policy": {
        "default": True,
        "service_mode_v2": {"mode": "warp"},
        "exclude": [{"address": "10.0.0.0/8"}],
    },
    "devices/settings": {"gateway_proxy_enabled": True, "use_zt_virtual_ip": True},
    "gateway/rules": [],
}
writes = []


def app_view(app):
    policies = {policy["id"]: policy for policy in state["access/policies"]}
    return {
        **app,
        "policies": [
            {"id": pid, "name": policies[pid]["name"]} for pid in app["policies"]
        ],
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, result):
        body = json.dumps(
            {"success": status < 400, "errors": [], "messages": [], "result": result}
        ).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            self.reply(403, None)
            return None
        if self.path == "/_writes":
            self.reply(200, writes)
            return None
        match = PREFIX.match(self.path)
        if not match:
            self.reply(404, None)
            return None
        return self.path[match.end() :].split("?")[0]

    def body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = self.route()
        if path is None:
            return
        if path == "tokens/verify":
            self.reply(200, {"status": "active"})
        elif path == "access/apps":
            self.reply(200, [app_view(app) for app in state[path]])
        elif path == "devices/policies":
            self.reply(200, [state["devices/policy"]])
        elif path in state:
            self.reply(200, state[path])
        else:
            self.reply(200, [])

    def write(self, method):
        path = self.route()
        if path is None:
            return
        body = self.body()
        writes.append({"method": method, "path": path, "keys": sorted(body)})
        parts = path.split("/")
        collection = "/".join(parts[:2])
        if method == "POST" and collection in state:
            item = {**body, "id": str(uuid.uuid4())}
            state[collection].append(item)
            result = app_view(item) if collection == "access/apps" else item
            self.reply(201, result)
        elif method == "PUT" and None in body.values():
            self.reply(400, None)
        elif method == "PUT" and len(parts) == 3 and collection in state:
            items = [item for item in state[collection] if item["id"] == parts[2]]
            if not items:
                self.reply(404, None)
                return
            items[0].clear()
            items[0].update({**body, "id": parts[2]})
            result = app_view(items[0]) if collection == "access/apps" else items[0]
            self.reply(200, result)
        elif method == "PUT" and path == "access/organizations":
            self.reply(400, None)
        elif method == "PUT" and path == "gateway/logging":
            state[path].update(body)
            self.reply(200, state[path])
        elif method == "PATCH" and path == "access/organizations":
            state[path].update(body)
            self.reply(200, state[path])
        elif method == "PATCH" and path == "devices/policy":
            if "include" in body:
                state[path].pop("exclude", None)
            state[path].update(body)
            self.reply(200, state[path])
        else:
            self.reply(404, None)

    def do_POST(self):
        self.write("POST")

    def do_PUT(self):
        self.write("PUT")

    def do_PATCH(self):
        self.write("PATCH")


HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
