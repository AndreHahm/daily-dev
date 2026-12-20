#!/usr/bin/env python3
"""Resolve the port a project's dev server listens on, from the project's files.

Usage: resolve-port.py [project-dir]    (default: the current directory)

Prints one JSON line, {"port": <n>, "source": "<file or default>"}, and exits 0,
or prints {"port": null, "source": null} and exits 1 when nothing names a port.
Exit 2 means the directory does not exist. Ports above 65535 are never valid
and never count. Python 3 standard library only.

Probe order, first hit wins:
  1. A numeric port literal in a framework config file (vite.config.*,
     next.config.*, nuxt.config.*, astro.config.*, svelte.config.*,
     angular.json, config/puma.rb). In the JavaScript configs a port inside a
     `server` or `devServer` block wins over any other, and a port inside an
     `hmr`, `preview`, or `proxy` block never counts, because those name a
     different server. A bare number counts, and so does the literal fallback
     of an environment lookup, such as the 3000 in `process.env.PORT || 3000`:
     with no PORT set, which is how the dev server is usually started, that
     fallback is the port. A value built from anything else is skipped.
  2. Procfile.dev or Procfile (the web line), then the app service of a
     docker-compose or compose file, then the dev, start, or serve script in
     package.json. A compose `ports:` list counts in block or flow form
     (`ports: ["3000:3000"]`).
  3. PORT= in .env.local, then .env.development, then .env, with surrounding
     quotes and an inline # comment stripped.
  4. The detected framework's default port (DEFAULTS below).

Instruction files (CLAUDE.md, AGENTS.md, README.md, and the like) are never
read: they mention ports in examples and troubleshooting that are not the dev
server's.
"""

import json
import os
import re
import sys

PORT_RE = r"([1-9][0-9]{1,4})"

# A port literal followed only by punctuation that ends the value, optionally
# behind an `||` or `??` fallback, as in `process.env.PORT || 3000`.
CONFIG_PORT = re.compile(
    r"""\bport["']?\s*[:=]\s*(?:[^,;{}\n]*?(?:\|\||\?\?)\s*)?["']?"""
    + PORT_RE
    + r"""["']?\s*(?:[,;})\]]|$)""",
    re.M,
)
# Config blocks whose port is the dev server's, and blocks whose port is not.
SERVER_BLOCKS = {"server", "devServer"}
OTHER_BLOCKS = {"hmr", "preview", "proxy"}
BLOCK_KEY = re.compile(r"""["']?([\w$-]+)["']?\s*[:=]?\s*\(?\s*$""")
PUMA_PORT = re.compile(r"^\s*port\s+\(?\s*" + PORT_RE + r"\s*\)?\s*$")
FLAG_PORT = re.compile(r"(?:--port[= ]\s*|(?<![\w-])-p[= ]?\s*|\bPORT=)" + PORT_RE + r"\b")

CONFIG_FILES = [
    f"{name}.config.{ext}"
    for name in ("vite", "next", "nuxt", "astro", "svelte")
    for ext in ("ts", "mts", "js", "mjs", "cjs")
]
COMPOSE_FILES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
APP_SERVICES = ("web", "app", "frontend", "client", "server", "dev", "site")
# Host ports of common backing services, which a compose file maps beside the app.
SERVICE_PORTS = {5432, 3306, 6379, 27017, 9200, 5672, 15672, 11211, 1025, 8025, 9000}
ENV_FILES = (".env.local", ".env.development", ".env")

# Default dev-server ports, by framework. Detection order matters: a
# meta-framework is checked before the bundler it builds on.
DEFAULTS = [
    ("next", 3000),
    ("nuxt", 3000),
    ("astro", 4321),
    ("sveltekit", 5173),
    ("remix-vite", 5173),
    ("remix", 3000),
    ("angular", 4200),
    ("gatsby", 8000),
    ("create-react-app", 3000),
    ("vite", 5173),
    ("rails", 3000),
    ("django", 8000),
    ("phoenix", 4000),
]


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def valid_port(value):
    return 0 < value <= 65535


def mask_comments(text):
    """Blank out // and /* */ comments, so a commented-out port does not count,
    and return the text with the object key that opens each brace outside a
    string: a list of (offset, key or None, +1 or -1)."""
    out, braces = list(text), []
    i, n, quote = 0, len(text), None
    while i < n:
        c = text[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "'\"`":
            quote = c
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end == -1 else end
            out[i:end] = " " * (end - i)
            i = end
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            out[i:end] = [ch if ch == "\n" else " " for ch in text[i:end]]
            i = end
            continue
        elif c == "{":
            m = BLOCK_KEY.search("".join(out[max(0, i - 80):i]))
            braces.append((i, m.group(1) if m else None, 1))
        elif c == "}":
            braces.append((i, None, -1))
        i += 1
    return "".join(out), braces


def config_port(text):
    """The dev-server port a JavaScript config names, or None."""
    masked, braces = mask_comments(text)
    preferred = fallback = None
    for m in CONFIG_PORT.finditer(masked):
        port = int(m.group(1))
        if not valid_port(port):
            continue
        stack = []
        for offset, key, step in braces:
            if offset >= m.start():
                break
            if step > 0:
                stack.append(key)
            elif stack:
                stack.pop()
        if OTHER_BLOCKS & set(stack):
            continue
        if SERVER_BLOCKS & set(stack):
            preferred = preferred or port
        else:
            fallback = fallback or port
    return preferred or fallback


def from_config(root):
    for name in CONFIG_FILES:
        text = read(os.path.join(root, name))
        if text is None:
            continue
        port = config_port(text)
        if port:
            return port, name
    text = read(os.path.join(root, "angular.json"))
    if text:
        try:
            projects = json.loads(text).get("projects", {})
        except (ValueError, AttributeError):
            projects = {}
        for project in projects.values() if isinstance(projects, dict) else ():
            try:
                port = project["architect"]["serve"]["options"]["port"]
            except (KeyError, TypeError):
                continue
            if isinstance(port, int) and valid_port(port):
                return port, "angular.json"
    text = read(os.path.join(root, "config", "puma.rb"))
    if text:
        for line in text.splitlines():
            m = PUMA_PORT.match(line)
            if m and valid_port(int(m.group(1))):
                return int(m.group(1)), "config/puma.rb"
    return None


def from_procfile(root):
    for name in ("Procfile.dev", "Procfile"):
        text = read(os.path.join(root, name))
        if text is None:
            continue
        for line in text.splitlines():
            if re.match(r"^\s*web\s*:", line):
                m = FLAG_PORT.search(line)
                if m and valid_port(int(m.group(1))):
                    return int(m.group(1)), name
    return None


def add_host_port(ports, item):
    """Append the host port a compose port entry publishes, if it names one."""
    value = item.strip().strip("'\"").split("/")[0]
    parts = value.split(":")
    # host:container or ip:host:container; a bare container port
    # publishes no fixed host port.
    if len(parts) >= 2:
        host = parts[-2].split("-")[0]
        if host.isdigit() and valid_port(int(host)):
            ports.append(int(host))


def compose_services(text):
    """Map each service to the host ports it publishes, from a plain compose file.

    A line-based reading, not a YAML parser: it handles the usual block layout
    (services:, two-level service keys, a ports: list in block or flow form)
    and ignores the rest.
    """
    services, current, in_services, in_ports = {}, None, False, False
    service_indent = ports_indent = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 0:
            in_services = stripped == "services:"
            current, in_ports = None, False
            continue
        if not in_services:
            continue
        if service_indent is None:
            service_indent = indent
        if indent == service_indent and stripped.endswith(":"):
            current, in_ports = stripped[:-1].strip("'\""), False
            services.setdefault(current, [])
            continue
        if current is None:
            continue
        if in_ports and (indent < ports_indent or (indent == ports_indent and not stripped.startswith("-"))):
            in_ports = False
        if stripped == "ports:":
            in_ports, ports_indent = True, indent
            continue
        flow = re.fullmatch(r"ports:\s*\[(.*)\]", stripped)
        if flow:
            for item in flow.group(1).split(","):
                add_host_port(services[current], item)
            continue
        if in_ports and stripped.startswith("-"):
            add_host_port(services[current], stripped[1:])
    return {name: ports for name, ports in services.items() if ports}


def from_compose(root):
    for name in COMPOSE_FILES:
        text = read(os.path.join(root, name))
        if text is None:
            continue
        services = compose_services(text)
        for service in APP_SERVICES:
            if service in services:
                return services[service][0], f"{name} ({service})"
        apps = {s: p for s, p in services.items() if not set(p) <= SERVICE_PORTS}
        if len(apps) == 1:
            service, ports = next(iter(apps.items()))
            return next(p for p in ports if p not in SERVICE_PORTS), f"{name} ({service})"
    return None


def package_json(root):
    text = read(os.path.join(root, "package.json"))
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def from_package_scripts(root):
    scripts = package_json(root).get("scripts")
    if not isinstance(scripts, dict):
        return None
    for name in ("dev", "start", "serve"):
        script = scripts.get(name)
        if isinstance(script, str):
            m = FLAG_PORT.search(script)
            if m and valid_port(int(m.group(1))):
                return int(m.group(1)), f"package.json (scripts.{name})"
    return None


def env_port(text):
    port = None
    for line in text.splitlines():
        m = re.match(r"^\s*(?:export\s+)?PORT\s*=(.*)$", line)
        if not m:
            continue
        value = m.group(1).strip()
        if value[:1] in ("'", '"') and value[0] in value[1:]:
            value = value[1:value.index(value[0], 1)]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        # Later assignments in one file override earlier ones.
        port = int(value) if re.fullmatch(PORT_RE, value) and valid_port(int(value)) else None
    return port


def from_env(root):
    for name in ENV_FILES:
        text = read(os.path.join(root, name))
        if text is None:
            continue
        port = env_port(text)
        if port:
            return port, name
    return None


def detect_framework(root):
    data = package_json(root)
    deps = {}
    for key in ("dependencies", "devDependencies"):
        if isinstance(data.get(key), dict):
            deps.update(data[key])
    found = set()
    if "next" in deps:
        found.add("next")
    if "nuxt" in deps or "nuxt3" in deps:
        found.add("nuxt")
    if "astro" in deps:
        found.add("astro")
    if "@sveltejs/kit" in deps:
        found.add("sveltekit")
    if "@remix-run/dev" in deps:
        found.add("remix-vite" if "vite" in deps else "remix")
    if "@angular/cli" in deps or os.path.isfile(os.path.join(root, "angular.json")):
        found.add("angular")
    if "gatsby" in deps:
        found.add("gatsby")
    if "react-scripts" in deps:
        found.add("create-react-app")
    if "vite" in deps or any(os.path.isfile(os.path.join(root, f"vite.config.{e}")) for e in ("ts", "mts", "js", "mjs", "cjs")):
        found.add("vite")
    gemfile = read(os.path.join(root, "Gemfile")) or ""
    if re.search(r"""^\s*gem\s+["']rails["']""", gemfile, re.M) or os.path.isfile(os.path.join(root, "bin", "rails")):
        found.add("rails")
    if os.path.isfile(os.path.join(root, "manage.py")):
        found.add("django")
    if re.search(r":phoenix\b", read(os.path.join(root, "mix.exs")) or ""):
        found.add("phoenix")
    for framework, port in DEFAULTS:
        if framework in found:
            return port, f"default for {framework}"
    return None


def main(argv):
    root = argv[1] if len(argv) > 1 else "."
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    for probe in (from_config, from_procfile, from_compose, from_package_scripts, from_env, detect_framework):
        hit = probe(root)
        if hit:
            print(json.dumps({"port": hit[0], "source": hit[1]}))
            return 0
    print(json.dumps({"port": None, "source": None}))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
