"""Local ORC pairing and read-only Wiki retrieval. No secrets in plugin configuration."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import urllib.request
from urllib.parse import urlsplit


class LabError(ValueError):
    pass


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def home():
    return Path(os.environ.get("ORC_GUILD_HOME") or Path.home() / ".orc-guild")


def discover():
    source_root = Path(__file__).resolve().parents[2]
    pointer = source_root / ".orc-workspace-root"
    if pointer.is_file():
        source_root = (source_root / pointer.read_text(encoding="utf-8").strip()).resolve(strict=True)
    for folder in (Path.cwd(), source_root):
        if (folder / "crc_next" / "colony_wiki.py").is_file():
            return folder.resolve()
    raise LabError("Run setup from a trusted ORC checkout or supply --checkout.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Connector:
    """Use only the locally paired checkout and its own configured client."""

    def __init__(self, root):
        root = Path(root).resolve()
        if not (root / "crc_next" / "colony_wiki.py").is_file():
            raise LabError("The linked checkout is unavailable. Reconnect it from the launcher.")
        if str(root) not in sys.path:
            sys.path.append(str(root))
        try:
            from crc_next import colony_wiki
            from sabrina_console_desktop import research_wiki_notes
            from sabrina_console_desktop.tools.custom import forgejo_collab_plugin
        except ImportError:
            raise LabError("The paired ORC connector could not load. Check its Python environment.") from None
        expected_modules = (
            (colony_wiki, "crc_next/colony_wiki.py"),
            (research_wiki_notes, "sabrina_console_desktop/research_wiki_notes.py"),
            (forgejo_collab_plugin, "sabrina_console_desktop/tools/custom/forgejo_collab_plugin.py"),
        )
        for module, relative in expected_modules:
            try:
                same_module = Path(module.__file__).samefile(root / relative)
            except OSError:
                same_module = False
            if not same_module:
                raise LabError("Restart the plugin to load this checkout.")
        self.index = colony_wiki
        self.notes = research_wiki_notes
        self.client, self.repo = forgejo_collab_plugin._resolve_forgejo_client()
        self.client.timeout = 3
        url = urlsplit(self.client.base_url)
        try:
            address = ipaddress.ip_address(url.hostname)
        except ValueError:
            address = None
        private = address and (address.is_loopback or any(address in ipaddress.ip_network(cidr)
            for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")))
        if (not private and url.hostname != "localhost") or url.scheme not in ("http", "https") or (
                url.username or url.password or url.query or url.fragment):
            raise LabError("Pair a local or private-IP Forgejo endpoint in ORC.")
        if not all(re.fullmatch(r"[\w.-]+", item) and item not in (".", "..")
                   for item in (self.client.owner, self.repo)):
            raise LabError("Invalid Forgejo repository.")
        # The connector runs in the dedicated local plugin process.
        urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()))
        self.binding = digest(json.dumps([str(root), str(self.index.VAULT.resolve()),
                                         self.client.base_url, self.client.owner, self.repo]))

    def search(self, topic):
        return self.index.search(topic)

    def page(self, slug):
        if not self.index.SLUG.fullmatch(slug) or slug in (".", ".."):
            raise LabError("Invalid source reference.")
        result = self.notes.read_page(self.client, self.repo, slug)
        if not result.get("ok") or not result.get("content", "").strip() or not result.get("revision"):
            raise LabError("Forgejo could not verify this page.")
        return result

    def terms(self, topic):
        return self.index.terms(topic)

    def check(self):
        index = self.index.search("research").get("ok") is True
        try:
            self.page(self.index.HOME)
            reachable = True
        except (LabError, OSError, ValueError):
            reachable = False
        return {"index": index, "forgejo": reachable}


def connect(root, project):
    source = Connector(root)
    if not source.search("research").get("ok"):
        raise LabError("The Paper Vault wiki index is unavailable. No pairing changed.")
    path = home()
    path.mkdir(parents=True, exist_ok=True)
    target = path / "lab.json"
    data = dict(checkout=str(root.resolve()), binding=source.binding, project=project)
    temp = path / ("pair-" + str(os.getpid()) + ".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(target)
    return source


def pairing():
    try:
        return json.loads((home() / "lab.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise LabError("The lab configuration is unreadable. Reconnect it from the launcher.") from None


def open_source(config):
    source = Connector(config["checkout"])
    if source.binding != config["binding"]:
        raise LabError("Lab settings changed. Review and reconnect your checkout.")
    return source


def locate(text, terms):
    """Rank a small live passage independently of mirror line numbers."""
    lines = text.splitlines() or [""]
    terms = set(terms)
    words = [set(re.findall(r"[a-z0-9]+", line.lower())) & terms for line in lines]
    best = (0, 0)
    for i, hit in enumerate(words):
        if hit:
            count = len(set.union(*words[i:i+5]))
            if count > best[0]:
                best = (count, i)
                if count == len(terms):
                    break
    start = max(0, best[1] - 1)
    end = min(len(lines), best[1] + 6)
    return best[0], [start + 1, end], "\n".join(lines[start:end])[:2500]


def verify(source, match, project, terms):
    slug = match["page"]
    ref = "R-" + digest(project + "/" + slug)[:12]
    row = dict(ref=ref, index_match=match["match"], verified=False, page=slug)
    try:
        doc = source.page(slug)
        count, lines, _ = locate(doc["content"], terms)
        row.update(verified=True, revision=doc["revision"][:12], lines=lines, matched=count,
                   source_ids=len(doc.get("source_ids", [])),
                   terms=len(terms), amendments=bool(doc["content"].partition(
                       "## Comments and proposed amendments")[2].strip()))
    except (LabError, ValueError, OSError, KeyError):
        pass
    return row


def local_excerpt(source, row, terms):
    """Only the same-origin desktop reader can access this function."""
    doc = source.page(row["page"])
    count, lines, passage = locate(doc["content"], terms)
    notes = doc["content"].partition("## Comments and proposed amendments")[2].strip()
    return dict(title=doc.get("title", "Forgejo"), ref=row["ref"], lines=lines, passage=passage,
                revision=doc["revision"][:12], changed=row.get("revision") != doc["revision"][:12],
                notes=notes[-1800:], matched=count)
