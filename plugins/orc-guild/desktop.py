"""Start an on-demand, loopback-only viewer or pair a trusted local ORC installation."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import time
import webbrowser

from guild_lab import Lab, LabError, project_key
from research import connect, discover, home
from server import invoke, page


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, kind="application/json", status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; default-src 'none'; "
                         "style-src 'unsafe-inline'; img-src data:; script-src 'unsafe-inline'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path != "/":
            return self.send("{}", status=404)
        self.server.last_used = time.monotonic()
        self.send(self.server.html, "text/html")

    def do_POST(self):
        if (self.path != "/guild" or self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get_content_type() != "application/json" or
                not secrets.compare_digest(self.headers.get("X-ORC-Session", ""), self.server.session)):
            return self.send("{}", status=403)
        self.server.last_used = time.monotonic()
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2_000_000:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            name, args = request["name"], request["arguments"]
            if name == "local_excerpt" and set(args) == {"project", "lookup", "ref"}:
                result = Lab.for_project(args["project"], private=True).execute("local_excerpt", **args)
            elif name in ("local_load", "local_save"):
                file = home() / "companions.json"
                if name == "local_save":
                    if set(args) != {"version", "guilds", "active", "people"} or args["version"] != 1:
                        raise ValueError
                    file.parent.mkdir(parents=True, exist_ok=True)
                    temp = file.with_suffix(".tmp")
                    temp.write_text(json.dumps(args), encoding="utf-8")
                    temp.replace(file)
                    result = {"saved": True}
                else:
                    result = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None
            else:
                result = invoke(name, args, private=True)
            payload = {"data": result}
        except LabError as exc:
            payload = {"error": str(exc)}
        except Exception:
            payload = {"error": "Check the local setup and request fields."}
        self.send(json.dumps(payload))


def viewer():
    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.timeout = 3
    http.host = "127.0.0.1:" + str(http.server_port)
    http.session = secrets.token_hex(24)
    http.last_used = time.monotonic()
    http.html = (page().replace("connect-src 'none'", "connect-src 'self'")
                 .replace("<head>", '<head><meta name="guild-session" content="' + http.session + '">', 1))
    return http


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--link", action="store_true", help="Pair the trusted ORC checkout with the plugin.")
    cli.add_argument("--setup", action="store_true", help="Offer a detected checkout and confirm before pairing.")
    cli.add_argument("--checkout", type=Path, help="Trusted ORC code containing the existing Forgejo connector.")
    cli.add_argument("--project", default="my-project")
    cli.add_argument("--no-browser", action="store_true")
    args = cli.parse_args()
    if args.setup:
        try:
            detected = discover()
        except LabError:
            detected = None
        print("ORC Guild uses Python code from the folder you choose and the Forgejo connection configured there.")
        print("Only use an ORC checkout you trust. Existing project data stays on this computer.")
        if detected:
            print("Detected", detected)
        entered = input("ORC folder (Enter to accept the detected folder, or type skip) > ").strip().strip('"')
        if entered.lower() == "skip" or not (entered or detected):
            return
        args.checkout = Path(entered).expanduser().resolve() if entered else detected
        args.project = input("Default project ID (Enter for sabrina) > ").strip().lower() or "sabrina"
        print("Pair", args.checkout, "with project", args.project)
        if input("Type yes to pair > ").strip().lower() != "yes":
            return
    if args.link or args.setup:
        try:
            connect(args.checkout or discover(), project_key(args.project))
            print("Paired the local index and ORC connector. Project", args.project)
        except (ImportError, LabError, OSError) as exc:
            cli.error(str(exc) if isinstance(exc, LabError) else "Check the trusted ORC folder and Python environment.")
        return
    with viewer() as http:
        url = "http://" + http.host + "/"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        while time.monotonic() - http.last_used < 3600:
            http.handle_request()


if __name__ == "__main__":
    main()
