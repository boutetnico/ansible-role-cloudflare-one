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
    "devices/settings": {"gateway_proxy_enabled": False, "use_zt_virtual_ip": True},
    "gateway/rules": [],
    "cfd_tunnel": [
        {
            "id": "deleted-tunnel",
            "name": "example",
            "deleted_at": "2026-01-01T00:00:00Z",
        }
    ],
    "zerotrust/routes/hostname": [
        {
            "id": "moved-route",
            "hostname": "app.example.com",
            "tunnel_id": "other-tunnel",
            "comment": "",
        },
        {
            "id": "removed-route",
            "hostname": "removed.example.com",
            "tunnel_id": "tunnel-example",
            "comment": "",
        },
        {
            "id": "other-route",
            "hostname": "other.example.com",
            "tunnel_id": "other-tunnel",
            "comment": "Not ours",
        },
    ],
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
        return self.path[match.end() :]

    def body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = self.route()
        if path is None:
            return
        path, _, query = path.partition("?")
        if path.startswith("cfd_tunnel/") and path.endswith("/token"):
            self.reply(200, "token-of-" + path.split("/")[1])
        elif path in ("cfd_tunnel", "zerotrust/routes/hostname"):
            items = state[path]
            if "is_deleted=false" in query:
                items = [item for item in items if not item.get("deleted_at")]
            self.reply(200, items)
        elif path == "tokens/verify":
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
        collection = next(
            (key for key in state if path == key or path.startswith(key + "/")), None
        )
        if collection is None:
            self.reply(404, None)
            return
        item_id = path[len(collection) + 1 :]
        if method == "PUT" and None in body.values():
            self.reply(400, None)
        elif isinstance(state[collection], dict):
            self.write_settings(method, collection, body)
        elif not item_id and method == "POST":
            # Predictable tunnel ids, so a seeded route can belong to the new tunnel
            if collection == "cfd_tunnel":
                item_id = "tunnel-" + body["name"]
            else:
                item_id = str(uuid.uuid4())
            item = {**body, "id": item_id}
            if collection == "cfd_tunnel":
                item["status"] = "inactive"
            state[collection].append(item)
            result = app_view(item) if collection == "access/apps" else item
            self.reply(201, result)
        elif item_id and method in ("PUT", "PATCH", "DELETE"):
            self.write_item(method, collection, item_id, body)
        else:
            self.reply(405, None)

    def write_settings(self, method, path, body):
        if method == "PUT" and path == "access/organizations":
            self.reply(400, None)
            return
        if method == "PATCH" and path == "devices/policy" and "include" in body:
            state[path].pop("exclude", None)
        state[path].update(body)
        self.reply(200, state[path])

    def write_item(self, method, collection, item_id, body):
        items = [item for item in state[collection] if item["id"] == item_id]
        if not items:
            self.reply(404, None)
            return
        item = items[0]
        if method == "DELETE":
            state[collection].remove(item)
        elif method == "PUT":
            item.clear()
            item.update({**body, "id": item_id})
        else:
            item.update(body)
        self.reply(200, app_view(item) if collection == "access/apps" else item)

    def do_POST(self):
        self.write("POST")

    def do_PUT(self):
        self.write("PUT")

    def do_PATCH(self):
        self.write("PATCH")

    def do_DELETE(self):
        self.write("DELETE")


HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
