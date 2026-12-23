#!/usr/bin/env python3
"""Maintain and read a team playbook: rule files grouped by development stage.

  playbook.py init    --playbook DIR --assets DIR
  playbook.py install --playbook DIR --assets DIR (--common | --pack NAME [--enabled yes|no|undecided] [--mode M]) [--refresh]
  playbook.py section --playbook DIR --name NAME [--joins a,b] [--opt-in FILE] [--enabled E] [--mode M] [--question TEXT]
  playbook.py link    --playbook DIR --path FILE (--stages a,b [--summary TEXT] | --remove)
  playbook.py index   --playbook DIR
  playbook.py select  --playbook DIR --stage STAGE [--paths PATH ...] [--ref COMMIT]
  playbook.py check   --playbook DIR [--assets DIR]

DIR for --playbook is the playbook folder (<artifacts>/playbook); --assets is the
skill's assets folder. The repository root is the playbook's git top level
(--repo overrides it). Every command prints JSON on stdout.

`init` writes PLAYBOOK.md from the template, installs the common rules, and
writes the index; it refuses when PLAYBOOK.md exists. `install` copies shipped
files, each with an `origin` record of the asset and a hash of its text (a
frontmatter line, or a trailing comment in a file without frontmatter), so
`check` can tell an untouched copy from an edited one; it never
overwrites a file unless --refresh is given and the copy is untouched. A pack
that installs into a section also writes its row in the sections table, and
with --enabled no or undecided it writes only that row. With --common --refresh it also
replaces the loading contract with the shipped one. `section` adds or updates a
row of the sections table, and `link` adds, updates, or removes a linked source
(a rule file elsewhere in the repository). `install` and `section` rewrite the
index.
`index` regenerates the rules table from each rule file's frontmatter and
prints the rows and each ID prefix's highest number. `select` prints the files a
stage loads (common, the stage, enabled sections that join it, and linked
sources), dropping retired files and, when --paths is given, files whose
`applies-to` matches none of them. With --ref it reads the playbook as COMMIT
holds it (regular files only), finding the repository from the current folder,
and adds "ref", the commit it read; a commit without the playbook prints an
empty "files" list with "missing": true. `check` validates the playbook and prints
{"ok", "problems", "warnings", "refresh", "stages", "prefixes"}; it exits 1 when there are
problems. Errors that stop a command exit 2 with the message on stderr.

Standard library only.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import shutil
import sys
import tempfile

STAGES = ("plan", "implement", "test", "review", "ship")
LEVELS = ("must", "should")
STATUSES = ("active", "proposed", "retired")
ENABLED = ("yes", "no", "undecided")
FRONTMATTER_KEYS = {"summary", "applies-to", "level", "status", "origin"}
INDEX_FILE = "PLAYBOOK.md"
NOT_RULE_FILES = re.compile(r"(^PACK\.md$|\.opt-in\.md$)")
RULE_HEADING = re.compile(r"^## ([A-Z][A-Z0-9]*)-(\d+): (.+)$")
INLINE_FIELD = re.compile(r"^\*\*(Rule|Why|Verify|Level|Status):\*\*\s*(.*)$")
EMPTY_CELL = {"", "-", "—"}
# A stage's rule text loads into every run of that stage; past about 16,000
# tokens it crowds out the work itself, so warn and let the team trim or scope it.
STAGE_BUDGET = 64 * 1024
# Text that asks an agent to act outside the stage it is in, which a person
# should look at; reported as candidates, never as problems.
OUT_OF_STAGE = re.compile(
    r"git push|force[- ]push|--force\b|--no-verify|\bskip(?:ping)? (?:the )?(?:review|tests?|checks|hooks|ci)\b"
    r"|\bdisable (?:the )?(?:tests?|checks|hooks|linters?)\b|\bwithout (?:approval|review)\b"
    r"|\bmerge (?:the )?(?:pr|pull request|branch)\b",
    re.IGNORECASE,
)


class Fail(Exception):
    pass


def markers(name):
    return f"<!-- dd-playbook:{name} -->", f"<!-- /dd-playbook:{name} -->"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


# --- frontmatter and rule parsing -------------------------------------------


def parse_value(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        items = [i.strip() for i in raw[1:-1].split(",") if i.strip()]
        return [unquote(i) for i in items]
    return unquote(raw)


def unquote(v):
    v = re.sub(r"\s+#.*$", "", v) if not v.startswith(("'", '"')) else v
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def split_frontmatter(text):
    """Return (dict, body, error). Only flat `key: value` lines are allowed."""
    if not text.startswith("---\n"):
        return None, text, "no frontmatter"
    if text.startswith("---\n---\n") or text == "---\n---":
        return {}, text[8:], None
    end = text.find("\n---\n", 4)
    if end < 0:
        end = text.find("\n---", 4)
        if end < 0 or text[end + 4:].strip():
            return None, text, "frontmatter is not closed"
    fm, errors = {}, []
    for n, line in enumerate(text[4:end].splitlines(), 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if not m:
            errors.append(f"line {n} is not `key: value`")
            continue
        fm[m.group(1)] = parse_value(m.group(2))
    body = text[end + 5:] if text[end:end + 5] == "\n---\n" else ""
    return fm, body, "; ".join(errors) or None


ORIGIN_COMMENT = re.compile(r"\n<!-- dd-playbook:origin (\S+) -->\n\Z")
CONTRACT_SHA = re.compile(r"(?m)^<!-- dd-playbook:contract-sha ([0-9a-f]+) -->\n?")


def without_origin(text):
    text = ORIGIN_COMMENT.sub("", text)
    return re.sub(r"(?m)^origin:.*\n", "", text, count=1)


def recorded_origin(text):
    """The `origin` a shipped copy records: its frontmatter line, or a trailing comment in a file without frontmatter."""
    fm = split_frontmatter(text)[0]
    if fm and fm.get("origin"):
        return str(fm["origin"])
    m = ORIGIN_COMMENT.search(text)
    return m.group(1) if m else ""


def stamp(text, origin):
    if split_frontmatter(text)[0] is not None:
        return text.replace("\n---\n", f"\norigin: {origin}@{digest(text)}\n---\n", 1)
    return text + f"\n<!-- dd-playbook:origin {origin}@{digest(text)} -->\n"


def sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:12]


def digest(text):
    return hashlib.sha256(without_origin(text).encode("utf-8")).hexdigest()[:12]


def parse_rules(body, default_level):
    """Rules in a file body: id, prefix, title, level, status, fields seen."""
    rules, cur, fence = [], None, None
    for n, line in enumerate(body.splitlines(), 1):
        f = re.match(r"^\s*(`{3,}|~{3,})", line)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif f.group(1)[0] == fence:
                fence = None
            continue
        if fence:
            continue
        m = RULE_HEADING.match(line)
        if m:
            cur = {"id": f"{m.group(1)}-{m.group(2)}", "prefix": m.group(1), "title": m.group(3).strip(),
                   "level": default_level, "status": "active", "fields": set(), "line": n, "verify_items": 0}
            rules.append(cur)
            continue
        if line.startswith(("## ", "# ")):
            cur = None
            continue
        if cur is None:
            continue
        f = INLINE_FIELD.match(line.strip())
        if f:
            key, val = f.group(1), re.sub(r"<!--.*?-->", "", f.group(2)).strip()
            cur["fields"].add(key)
            if key == "Level":
                cur["level"] = val
            elif key == "Status":
                cur["status"] = val
        elif "Verify" in cur["fields"] and re.match(r"^\s*[-*] \S", line):
            cur["verify_items"] += 1
    return rules


def load_rule_file(path):
    text = read(path)
    fm, body, err = split_frontmatter(text)
    info = {"text": text, "frontmatter": fm or {}, "error": err, "rules": []}
    if fm is not None:
        level = fm.get("level", "must")
        info["rules"] = parse_rules(body, level)
    return info


def applies_to(fm):
    v = fm.get("applies-to")
    if v in (None, "", []):
        return []
    return v if isinstance(v, list) else [v]


def strongest(info):
    active = [r for r in info["rules"] if r["status"] == "active"]
    if not active:
        return info["frontmatter"].get("level", "must")
    return "must" if any(r["level"] == "must" for r in active) else "should"


# --- globs --------------------------------------------------------------------


def glob_regex(glob):
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1
        elif glob[i] == "[" and "]" in glob[i + 1:]:
            j = glob.index("]", i + 1)
            body = glob[i + 1:j]
            body = "^" + body[1:] if body.startswith("!") else body
            out, i = out + "[" + body.replace("\\", "\\\\") + "]", j + 1
        else:
            out, i = out + re.escape(glob[i]), i + 1
    return re.compile(out + r"\Z")


def glob_matches(glob, path):
    glob = glob.removeprefix("./")
    path = path.removeprefix("./")
    if glob_regex(glob).match(path):
        return True
    plain = glob.rstrip("/")
    return not re.search(r"[*?\[]", plain) and path.startswith(plain + "/")


# --- the index file -------------------------------------------------------------


def block(text, name):
    start, end = markers(name)
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        return None
    return text[text.index(start) + len(start):text.index(end)]


def replace_block(text, name, content):
    start, end = markers(name)
    a, b = text.index(start) + len(start), text.index(end)
    return text[:a] + "\n" + content.strip("\n") + "\n" + text[b:]


def cells(line):
    parts = re.split(r"(?<!\\)\|", line.strip())[1:-1]
    return [p.strip().replace("\\|", "|") for p in parts]


def table_rows(content):
    rows = []
    for line in (content or "").splitlines():
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and all(re.fullmatch(r":?-{3,}:?", x) for x in c):
            continue
        rows.append(c)
    return rows[1:]  # drop the header


def plain(cell):
    v = cell.strip().strip("`").strip()
    m = re.fullmatch(r"\[([^\]]*)\]\(([^)]*)\)", cell.strip())
    if m:
        v = m.group(2)
    return "" if v in EMPTY_CELL else v


def csv(cell):
    return [x.strip().strip("`") for x in plain(cell).split(",") if x.strip()]


def esc(v):
    return (v or "—").replace("|", "\\|").replace("\n", " ")


SECTIONS_HEADER = "| Section | Joins | Opt-in | Enabled | Mode | Question |\n|---|---|---|---|---|---|"
LINKS_HEADER = "| Source | Stages | Summary |\n|---|---|---|"
INDEX_HEADER = "| File | Stage | Applies to | Level | Rules | Status | Summary |\n|---|---|---|---|---|---|---|"


def read_sections(text):
    out = []
    for c in table_rows(block(text, "sections")):
        c += [""] * (6 - len(c))
        out.append({"name": plain(c[0]), "joins": csv(c[1]), "opt_in": plain(c[2]), "enabled": plain(c[3]) or "yes",
                    "mode": plain(c[4]), "question": "" if c[5].strip() in EMPTY_CELL else c[5].strip()})
    return out


def sections_table(sections):
    rows = [SECTIONS_HEADER]
    for s in sections:
        opt = f"`{s['opt_in']}`" if s["opt_in"] else "—"
        rows.append(f"| `{s['name']}` | {', '.join(s['joins'])} | {opt} | {s['enabled']} | {esc(s['mode'])} | {esc(s['question'])} |")
    return "\n".join(rows)


def read_links(text):
    out = []
    for c in table_rows(block(text, "links")):
        c += [""] * (3 - len(c))
        out.append({"path": plain(c[0]), "stages": csv(c[1]), "summary": c[2].strip()})
    return out


# --- locating things -------------------------------------------------------------


def repo_root(playbook, override):
    if override:
        return os.path.abspath(override)
    r = subprocess.run(["git", "-C", playbook if os.path.isdir(playbook) else os.path.dirname(playbook) or ".",
                        "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else os.getcwd()


def load_index(playbook):
    path = os.path.join(playbook, INDEX_FILE)
    if not os.path.isfile(path):
        raise Fail(f"{path}: no playbook here; run init first")
    return path, read(path)


def rule_files(playbook):
    """(group, relative path) for every rule file directly inside a playbook folder."""
    out = []
    for d in sorted(os.listdir(playbook)):
        full = os.path.join(playbook, d)
        if not os.path.isdir(full) or d.startswith("."):
            continue
        for f in sorted(os.listdir(full)):
            if f.endswith(".md") and not NOT_RULE_FILES.search(f) and os.path.isfile(os.path.join(full, f)):
                out.append((d, f"{d}/{f}"))
    return out


def group_order(group):
    if group == "common":
        return (0, 0, group)
    if group in STAGES:
        return (1, STAGES.index(group), group)
    return (2, 0, group)


# --- commands ---------------------------------------------------------------------


def build_index(playbook):
    path, text = load_index(playbook)
    rows, prefixes, lines = [], {}, [INDEX_HEADER]
    files = sorted(rule_files(playbook), key=lambda gf: (group_order(gf[0]), gf[1]))
    for group, rel in files:
        info = load_rule_file(os.path.join(playbook, rel))
        fm = info["frontmatter"]
        active = [r for r in info["rules"] if r["status"] == "active"]
        globs = applies_to(fm)
        row = {"file": rel, "stage": group, "applies_to": globs, "level": strongest(info), "rules": len(active),
               "status": fm.get("status", "active"), "summary": fm.get("summary", "")}
        rows.append(row)
        for r in info["rules"]:
            p = prefixes.setdefault(r["prefix"], {"file": rel, "highest": 0})
            p["highest"] = max(p["highest"], int(r["id"].split("-")[1]))
        scope = ", ".join(f"`{g}`" for g in globs) or "all"
        lines.append(f"| [{rel}]({rel}) | {group} | {scope} | {row['level']} | {row['rules']} | {row['status']} | {esc(row['summary'])} |")
    return path, text, rows, prefixes, "\n".join(lines)


def cmd_index(a):
    path, text, rows, prefixes, table = build_index(a.playbook)
    if block(text, "index") is None:
        raise Fail(f"{path}: the index markers are missing or repeated")
    new = replace_block(text, "index", table)
    if new != text:
        write(path, new)
    for p in prefixes.values():
        p["next"] = p["highest"] + 1
    return {"changed": new != text, "rows": rows, "prefixes": prefixes}


def upsert_section(playbook, row):
    path, text = load_index(playbook)
    if block(text, "sections") is None:
        raise Fail(f"{path}: the sections markers are missing or repeated")
    sections = read_sections(text)
    cur = next((s for s in sections if s["name"] == row["name"]), None)
    if cur is None:
        if not row.get("joins"):
            raise Fail(f"section {row['name']}: a new section needs --joins")
        cur = {"name": row["name"], "joins": [], "opt_in": "", "enabled": "yes", "mode": "", "question": ""}
        sections.append(cur)
    for k, v in row.items():
        if v is not None:
            cur[k] = v
    errs = section_errors(cur)
    if errs:
        raise Fail(f"section {cur['name']}: {'; '.join(errs)}")
    write(path, replace_block(text, "sections", sections_table(sections)))
    return cur


def section_errors(s):
    errs = []
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", s["name"] or ""):
        errs.append("the name must be lowercase letters, digits, and hyphens")
    if s["name"] in STAGES or s["name"] == "common":
        errs.append("a section cannot take a stage's name")
    if not s["joins"]:
        errs.append("it joins no stage")
    for j in s["joins"]:
        if j not in STAGES:
            errs.append(f"joins unknown stage '{j}' (stages: {', '.join(STAGES)})")
    if s["enabled"] not in ENABLED:
        errs.append(f"enabled must be one of {', '.join(ENABLED)}")
    if s["mode"] and s["enabled"] != "yes":
        errs.append("a mode is recorded only when the section is enabled")
    if not s["opt_in"] and s["enabled"] != "yes":
        errs.append("only an opt-in section can be disabled or undecided")
    return errs


def cmd_section(a):
    opt_in = a.opt_in if a.opt_in is None or "/" in a.opt_in else f"{a.name}/{a.opt_in}"
    row = {"name": a.name, "joins": [j.strip() for j in a.joins.split(",") if j.strip()] if a.joins is not None else None,
           "opt_in": opt_in, "enabled": a.enabled, "mode": a.mode, "question": a.question}
    cur = upsert_section(a.playbook, row)
    cmd_index(a)
    return {"section": cur}


def inside(path, folder):
    folder = os.path.realpath(folder)
    return os.path.commonpath([os.path.realpath(path), folder]) == folder


def links_table(links):
    rows = [LINKS_HEADER]
    for l in links:
        rows.append(f"| `{l['path']}` | {', '.join(l['stages'])} | {esc(l['summary'])} |")
    return "\n".join(rows)


def cmd_link(a):
    path, text = load_index(a.playbook)
    if block(text, "links") is None:
        raise Fail(f"{path}: the links markers are missing or repeated")
    repo = repo_root(a.playbook, a.repo)
    src = a.path.removeprefix("./")
    old = read_links(text)
    links = [l for l in old if l["path"] != src]
    if a.remove and len(links) == len(old):
        raise Fail(f"{src} is not a linked source")
    if not a.remove:
        stages = [x.strip() for x in (a.stages or "").split(",") if x.strip()]
        bad = [x for x in stages if x not in STAGES]
        if not stages or bad:
            raise Fail(f"--stages needs one or more of {', '.join(STAGES)}" + (f", not {', '.join(bad)}" if bad else ""))
        full = os.path.realpath(os.path.join(repo, src))
        if os.path.isabs(src) or not inside(full, repo):
            raise Fail(f"{src}: a linked source must be a file inside the repository, given relative to its root")
        if not os.path.isfile(full):
            raise Fail(f"{src}: no such file in the repository")
        if inside(full, a.playbook):
            raise Fail(f"{src} is inside the playbook; a linked source lives elsewhere")
        links.append({"path": src, "stages": stages, "summary": a.summary or ""})
    write(path, replace_block(text, "links", links_table(links)))
    return {"links": links}


def set_contract(text, content):
    """Replace the contract block and record its hash on the line after the block."""
    text = CONTRACT_SHA.sub("", replace_block(text, "contract", content))
    end = markers("contract")[1]
    return text.replace(end, f"{end}\n<!-- dd-playbook:contract-sha {sha(block(text, 'contract'))} -->", 1)


def contract_state(text, template):
    """None (markers broken), "current" (nothing new shipped), "refresh" (untouched copy of an older contract),
    or "merge" (the team edited a contract that has since changed)."""
    cur, shipped = block(text, "contract"), block(template, "contract")
    if cur is None or shipped is None:
        return None
    m = CONTRACT_SHA.search(text)
    recorded = m.group(1) if m else None
    if cur == shipped or sha(shipped) == recorded:
        return "current"
    return "refresh" if recorded == sha(cur) else "merge"


def install_file(src, dest, origin, refresh):
    text = read(src)
    fm, _, err = split_frontmatter(text)
    if err and fm is not None or (fm is None and not src.endswith(".opt-in.md")):
        raise Fail(f"{src}: shipped file has bad frontmatter ({err})")
    stamped = stamp(text, origin)
    if os.path.exists(dest):
        cur = read(dest)
        rec = recorded_origin(cur)
        untouched = "@" in rec and rec.rsplit("@", 1)[1] == digest(cur)
        if not refresh:
            return "exists"
        if not untouched:
            return "edited"
        if cur == stamped:
            return "current"
    write(dest, stamped)
    return "installed"


def cmd_install(a):
    assets, results, section = os.path.abspath(a.assets), [], None
    load_index(a.playbook)
    if a.common:
        src_dir, target, origin_base = os.path.join(assets, "common"), "common", "dd-playbook/common"
        if a.refresh:
            path, text = load_index(a.playbook)
            state = contract_state(text, read(os.path.join(assets, INDEX_FILE)))
            if state is None:
                raise Fail(f"{path}: the contract markers are missing or repeated")
            if state == "refresh":
                write(path, set_contract(text, block(read(os.path.join(assets, INDEX_FILE)), "contract")))
                results.append({"file": INDEX_FILE, "result": "contract refreshed"})
            elif state == "merge":
                results.append({"file": INDEX_FILE, "result": "contract edited"})
    else:
        src_dir = os.path.join(assets, "packs", a.pack)
        manifest = os.path.join(src_dir, "PACK.md")
        if not os.path.isfile(manifest):
            known = sorted(os.listdir(os.path.join(assets, "packs")))
            raise Fail(f"no pack '{a.pack}' (packs: {', '.join(known)})")
        pack = split_frontmatter(read(manifest))[0] or {}
        origin_base = f"dd-playbook/packs/{a.pack}"
        if pack.get("stage"):
            target = pack["stage"]
            if target not in STAGES:
                raise Fail(f"pack {a.pack} names unknown stage '{target}'")
            if a.enabled not in (None, "yes") or a.mode:
                raise Fail(f"pack {a.pack} installs into the {target} stage, which takes no --enabled or --mode")
        else:
            target = pack.get("section")
            opt = pack.get("opt-in", "")
            row = next((s for s in read_sections(load_index(a.playbook)[1]) if s["name"] == target), None)
            enabled = a.enabled or (row["enabled"] if row else None) or ("yes" if not opt else None)
            if enabled is None:
                raise Fail(f"pack {a.pack} is opt-in: pass --enabled yes, no, or undecided with the team's answer")
            modes = pack.get("modes") or []
            mode = a.mode if a.mode is not None else (row["mode"] if row and enabled == "yes" else "")
            if mode and mode not in modes:
                raise Fail(f"pack {a.pack} offers modes {', '.join(modes) or 'none'}, not '{mode}'")
            if enabled == "yes" and modes and not mode:
                raise Fail(f"pack {a.pack} offers modes {', '.join(modes)}: pass --mode with the one the team chose")
            question = ""
            if opt:
                opt_text = read(os.path.join(src_dir, opt))
                q = (re.search(r"^\*\*Question:\*\*\s*(.+)$", opt_text, re.MULTILINE)
                     or re.search(r"^(?![#>-])(.*\S.*\?)\s*$", opt_text, re.MULTILINE))
                question = q.group(1).strip() if q else ""
            section = upsert_section(a.playbook, {"name": target, "joins": pack.get("joins") or [],
                                                  "opt_in": f"{target}/{opt}" if opt else "", "enabled": enabled,
                                                  "mode": mode if enabled == "yes" else "", "question": question})
            if enabled != "yes":
                cmd_index(a)
                return {"installed": [], "section": section}
            if opt:
                res = install_file(os.path.join(src_dir, opt), os.path.join(a.playbook, target, opt), f"{origin_base}/{opt}", a.refresh)
                results.append({"file": f"{target}/{opt}", "result": res})
    for f in sorted(os.listdir(src_dir)):
        if f.endswith(".md") and not NOT_RULE_FILES.search(f):
            res = install_file(os.path.join(src_dir, f), os.path.join(a.playbook, target, f), f"{origin_base}/{f}", a.refresh)
            results.append({"file": f"{target}/{f}", "result": res})
    cmd_index(a)
    return {"installed": results, "section": section}


def cmd_init(a):
    path = os.path.join(a.playbook, INDEX_FILE)
    if os.path.exists(path):
        raise Fail(f"{path} exists; use the other commands to change it")
    template = os.path.join(os.path.abspath(a.assets), INDEX_FILE)
    write(path, set_contract(read(template), block(read(template), "contract")))
    a.common, a.pack, a.refresh, a.enabled, a.mode = True, None, False, None, None
    out = cmd_install(a)
    return {"playbook": path, "installed": out["installed"]}


def stage_files(playbook, repo, text, stage):
    """Every file the stage loads before path filtering: (path relative to repo, group, info or None, section)."""
    files = [(g, rel) for g, rel in rule_files(playbook) if g == "common" or g == stage]
    sections = {s["name"]: s for s in read_sections(text)}
    out, held = [], []
    for g, rel in sorted(files, key=lambda gf: (group_order(gf[0]), gf[1])):
        out.append((os.path.relpath(os.path.join(playbook, rel), repo), g, load_rule_file(os.path.join(playbook, rel)), None))
    for s in sorted(sections.values(), key=lambda s: s["name"]):
        if stage not in s["joins"]:
            continue
        if s["enabled"] != "yes":
            held.append({"section": s["name"], "enabled": s["enabled"]})
            continue
        for g, rel in rule_files(playbook):
            if g == s["name"]:
                out.append((os.path.relpath(os.path.join(playbook, rel), repo), g, load_rule_file(os.path.join(playbook, rel)), s))
    for link in read_links(text):
        if stage in link["stages"]:
            out.append((link["path"], "linked", None, None))
    return out, held


def git_out(repo, args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if r.returncode != 0:
        raise Fail(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip() or 'failed'}")
    return r.stdout


def cmd_select_ref(a):
    repo = a.repo and os.path.abspath(a.repo)
    if not repo:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            raise Fail("--ref needs a git repository")
        repo = r.stdout.strip()
    # Spell the path inside the commit lexically: resolving links would follow the working tree.
    if os.path.isabs(a.playbook_arg):
        # Only the leading folders that spell the repository root are resolved, the shortest such prefix.
        path, top, tries = os.path.normpath(a.playbook_arg), os.path.realpath(repo), []
        parts = path.split(os.sep)
        for i in range(1, len(parts) + 1):
            head = os.sep.join(parts[:i]) or os.sep
            if os.path.realpath(head) == top:
                tries = [os.path.relpath(path, head)]
                break
    else:
        prefix = "" if a.repo else subprocess.run(["git", "rev-parse", "--show-prefix"], capture_output=True, text=True).stdout.strip()
        tries = [os.path.normpath(os.path.join(prefix, a.playbook_arg))]
    rel = next((r for r in tries if r != ".." and not r.startswith(".." + os.sep) and not os.path.isabs(r)), None)
    if rel is None:
        raise Fail(f"{a.playbook_arg} is outside the repository {repo}")
    rel = "" if rel == "." else rel.replace(os.sep, "/")
    try:
        commit = git_out(repo, ["rev-parse", "--verify", "--quiet", "--end-of-options", a.ref + "^{commit}"]).decode().strip()
    except Fail:
        raise Fail(f"--ref {a.ref} names no commit in this repository")
    tmp = tempfile.mkdtemp(prefix="daily-dev-playbook.")
    try:
        prefix = rel + "/" if rel else ""
        for entry in git_out(repo, ["ls-tree", "-r", "-z", "--full-tree", commit, "--", prefix or "."]).split(b"\0"):
            if not entry:
                continue
            meta, path = entry.decode("utf-8", "surrogateescape").split("\t", 1)
            mode, kind, sha = meta.split()
            if kind != "blob" or mode not in ("100644", "100755") or not path.startswith(prefix):
                continue  # a link or submodule could point anywhere, so it is not read
            dest = os.path.join(tmp, *path.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(git_out(repo, ["cat-file", "blob", sha]))
        pb = os.path.join(tmp, *rel.split("/")) if rel else tmp
        if not os.path.isfile(os.path.join(pb, INDEX_FILE)):
            if a.stage not in STAGES:
                raise Fail(f"unknown stage '{a.stage}' (stages: {', '.join(STAGES)})")
            return {"stage": a.stage, "ref": commit, "missing": True, "files": [], "skipped": [], "sections_off": []}
        a.playbook, a.repo = pb, tmp
        out = cmd_select(a)
        kept = []
        for f in out["files"]:
            if f["group"] == "linked":
                entry = git_out(repo, ["ls-tree", "-z", "--full-tree", commit, "--", f["path"]]).split(b"\0")[0]
                if not entry or entry.split()[0] not in (b"100644", b"100755"):
                    out["skipped"].append({"path": f["path"], "reason": "not a regular file at the commit"})
                    continue
            kept.append(f)
        out["files"] = kept
        return {"ref": commit, **out}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_select(a):
    if a.stage not in STAGES:
        raise Fail(f"unknown stage '{a.stage}' (stages: {', '.join(STAGES)})")
    _, text = load_index(a.playbook)
    repo = repo_root(a.playbook, a.repo)
    paths = [p.removeprefix("./") for p in (a.paths or [])]
    files, held = stage_files(a.playbook, repo, text, a.stage)
    chosen, skipped = [], []
    for path, group, info, section in files:
        if info is None:
            chosen.append({"path": path, "group": group})
            continue
        fm = info["frontmatter"]
        globs = applies_to(fm)
        if fm.get("status") == "retired":
            skipped.append({"path": path, "reason": "retired"})
            continue
        if paths and globs and not any(glob_matches(g, p) for g in globs for p in paths):
            skipped.append({"path": path, "reason": "applies-to matches no path in scope"})
            continue
        entry = {"path": path, "group": group, "level": strongest(info), "status": fm.get("status", "active"),
                 "applies_to": globs, "rules": [r["id"] for r in info["rules"] if r["status"] == "active"],
                 "proposed": [r["id"] for r in info["rules"] if r["status"] == "proposed"]}
        if section:
            entry.update({k: section[k] for k in ("mode", "opt_in") if section[k]})
            if section["opt_in"]:
                entry["opt_in"] = os.path.relpath(os.path.join(a.playbook, section["opt_in"]), repo)
        chosen.append(entry)
    return {"stage": a.stage, "files": chosen, "skipped": skipped, "sections_off": held}


def removed_in_git(repo, rel):
    """True when git shows the file existed: tracked but missing now, or deleted in an earlier commit."""
    tracked = subprocess.run(["git", "-C", repo, "ls-files", "--error-unmatch", "--", rel], capture_output=True, text=True)
    if tracked.returncode == 0:
        return True
    log = subprocess.run(["git", "-C", repo, "log", "--diff-filter=D", "--format=%h", "-1", "--", rel], capture_output=True, text=True)
    return bool(log.stdout.strip())


def tracked_files(repo):
    r = subprocess.run(["git", "-C", repo, "ls-files", "-z"], capture_output=True, text=True)
    return [p for p in r.stdout.split("\0") if p] if r.returncode == 0 else None


def cmd_check(a):
    problems, warnings, refresh = [], [], []

    def problem(path, msg, line=None):
        problems.append({"path": path, "line": line, "message": msg} if line else {"path": path, "message": msg})

    def warn(path, msg, line=None):
        warnings.append({"path": path, "line": line, "message": msg} if line else {"path": path, "message": msg})

    pb = a.playbook
    _, text = load_index(pb)
    repo = repo_root(pb, a.repo)
    rel_pb = os.path.relpath(pb, repo)
    rel_index = f"{rel_pb}/{INDEX_FILE}"

    for name in ("contract", "sections", "links", "index"):
        if block(text, name) is None:
            problem(rel_index, f"the {name} markers are missing or repeated")
    if problems:
        return {"ok": False, "problems": problems, "warnings": warnings, "refresh": refresh, "stages": {}}

    sections = read_sections(text)
    names = [s["name"] for s in sections]
    for s in sections:
        for e in section_errors(s):
            problem(rel_index, f"section {s['name']}: {e}")
        if names.count(s["name"]) > 1:
            problem(rel_index, f"section {s['name']} is listed more than once")
        folder = os.path.join(pb, s["name"])
        if s["enabled"] == "yes" and not os.path.isdir(folder):
            problem(rel_index, f"section {s['name']} is enabled but {rel_pb}/{s['name']}/ does not exist")
        if s["opt_in"] and os.path.isdir(folder) and not os.path.isfile(os.path.join(pb, s["opt_in"])):
            problem(rel_index, f"section {s['name']}: opt-in file {s['opt_in']} does not exist")

    for d in sorted(os.listdir(pb)):
        full = os.path.join(pb, d)
        if not os.path.isdir(full) or d.startswith("."):
            continue
        if d != "common" and d not in STAGES and d not in names:
            problem(f"{rel_pb}/{d}", "folder is neither a stage nor a section in the sections table")
        for f in sorted(os.listdir(full)):
            if os.path.isdir(os.path.join(full, f)):
                problem(f"{rel_pb}/{d}/{f}", "rule files sit directly in a stage or section folder, not in subfolders")
    if not os.path.isdir(os.path.join(pb, "common")):
        problem(f"{rel_pb}/common", "the common folder is missing")

    tracked = tracked_files(repo)
    if tracked is None:
        warn(rel_pb, "not in a git repository, so applies-to globs were not checked")
    seen_ids, prefix_file = {}, {}
    for group, rel in rule_files(pb):
        shown = f"{rel_pb}/{rel}"
        info = load_rule_file(os.path.join(pb, rel))
        fm = info["frontmatter"]
        if info["error"]:
            problem(shown, f"frontmatter: {info['error']}")
            if not fm:
                continue
        if not str(fm.get("summary", "")).strip():
            problem(shown, "frontmatter has no summary")
        if fm.get("level", "must") not in LEVELS:
            problem(shown, f"frontmatter level '{fm.get('level')}' is not must or should")
        if fm.get("status", "active") not in STATUSES:
            problem(shown, f"frontmatter status '{fm.get('status')}' is not active, proposed, or retired")
        for k in sorted(set(fm) - FRONTMATTER_KEYS):
            warn(shown, f"frontmatter key '{k}' is not one the playbook reads")
        if not info["rules"]:
            problem(shown, "holds no rule (a `## PREFIX-NN: title` heading)")
        prefixes = {r["prefix"] for r in info["rules"]}
        if len(prefixes) > 1:
            problem(shown, f"mixes ID prefixes {', '.join(sorted(prefixes))}; one file has one prefix")
        for p in prefixes:
            if p in prefix_file and prefix_file[p] != shown:
                problem(shown, f"ID prefix {p} is already used by {prefix_file[p]}")
            prefix_file.setdefault(p, shown)
        body_offset = info["text"][:len(info["text"]) - len(split_frontmatter(info["text"])[1])].count("\n")
        for r in info["rules"]:
            line = r["line"] + body_offset
            if r["id"] in seen_ids:
                problem(shown, f"rule ID {r['id']} is also used at {seen_ids[r['id']]}", line)
            seen_ids.setdefault(r["id"], f"{shown}:{line}")
            if r["level"] not in LEVELS:
                problem(shown, f"{r['id']}: level '{r['level']}' is not must or should", line)
            if r["status"] not in STATUSES:
                problem(shown, f"{r['id']}: status '{r['status']}' is not active, proposed, or retired", line)
            if r["status"] != "retired":
                for field in ("Rule", "Verify"):
                    if field not in r["fields"]:
                        problem(shown, f"{r['id']}: no **{field}:** line", line)
                if "Verify" in r["fields"] and not r["verify_items"]:
                    problem(shown, f"{r['id']}: **Verify:** lists no check", line)
                if "Why" not in r["fields"]:
                    warn(shown, f"{r['id']}: no **Why:** line, so nobody can tell later whether the rule still holds", line)
        fence = None
        for n, ln in enumerate(info["text"].splitlines(), 1):
            f = re.match(r"^\s*(`{3,}|~{3,})", ln)
            if f:
                fence = f.group(1)[0] if fence is None else (None if f.group(1)[0] == fence else fence)
                continue
            m = None if fence else OUT_OF_STAGE.search(ln)
            if m:
                warn(shown, f"asks for '{m.group(0)}', an action outside a stage's own work; have a person confirm it", n)
        for g in applies_to(fm):
            if any("**" in seg and seg != "**" for seg in g.split("/")):
                warn(shown, f"applies-to glob '{g}' has a ** inside a path segment, which git reads differently; "
                            "write * there, or make ** a whole segment such as src/**/*.py")
        if tracked is not None:
            for g in applies_to(fm):
                if not any(glob_matches(g, p) for p in tracked):
                    problem(shown, f"applies-to glob '{g}' matches no tracked file")

    _, _, _, prefixes, table = build_index(pb)
    for p in prefixes.values():
        p["next"] = p["highest"] + 1
    if block(text, "index").strip("\n") != table:
        problem(rel_index, "the rules table is out of date; run index")

    for link in read_links(text):
        if not link["path"]:
            problem(rel_index, "a linked source has no path")
            continue
        if os.path.isabs(link["path"]) or not inside(os.path.join(repo, link["path"]), repo):
            problem(rel_index, f"linked source {link['path']} is outside the repository, so teammates never have it")
        elif not os.path.exists(os.path.join(repo, link["path"])):
            problem(rel_index, f"linked source {link['path']} does not exist")
        if not link["stages"]:
            problem(rel_index, f"linked source {link['path']} names no stage")
        for st in link["stages"]:
            if st not in STAGES:
                problem(rel_index, f"linked source {link['path']}: unknown stage '{st}'")

    stage_sizes = {}
    for st in STAGES:
        files, _ = stage_files(pb, repo, text, st)
        size = 0
        for path, _, info, _ in files:
            if info and info["frontmatter"].get("status") == "retired":
                continue
            full = os.path.join(repo, path)
            size += len(info["text"].encode("utf-8")) if info else (os.path.getsize(full) if os.path.isfile(full) else 0)
        stage_sizes[st] = size
        if size > STAGE_BUDGET:
            warn(rel_pb, f"stage {st} loads {size // 1024} KiB of rules, over the {STAGE_BUDGET // 1024} KiB budget; "
                         "scope files with applies-to or retire rules the team no longer needs")

    ign = subprocess.run(["git", "-C", repo, "check-ignore", "-v", "--no-index", "--", rel_index], capture_output=True, text=True)
    if ign.returncode == 0:
        src = ign.stdout.split("\t")[0].strip()
        problem(rel_index, f"git ignores the playbook ({src}), so teammates never get it")

    for name in ("CLAUDE.md", "AGENTS.md"):
        path = os.path.join(repo, name)
        if not os.path.isfile(path):
            warn(name, "missing, so tools that read it never see the playbook pointer")
            continue
        body = read(path)
        if rel_index not in body:
            warn(name, f"has no pointer to {rel_index}")
        if name == "CLAUDE.md" and not re.search(rf"(?m)^@{re.escape(rel_index)}\s*$", body):
            warn(name, f"has no `@{rel_index}` import line")

    if a.assets:
        assets = os.path.abspath(a.assets)
        tmpl = os.path.join(assets, INDEX_FILE)
        state = contract_state(text, read(tmpl)) if os.path.isfile(tmpl) else None
        if state in ("refresh", "merge"):
            refresh.append({"path": rel_index, "kind": "contract", "action": state,
                            "message": "the shipped loading contract changed" + ("; the team edited this copy" if state == "merge" else "")})
        for f in sorted(os.listdir(os.path.join(assets, "common"))):
            rel = f"{rel_pb}/common/{f}"
            if not f.endswith(".md") or os.path.isfile(os.path.join(pb, "common", f)):
                continue
            if removed_in_git(repo, rel):
                problem(rel, "a shipped common rule file was removed; restore it and retire the rules the team disagrees with")
            else:
                refresh.append({"path": rel, "kind": "rules", "source": f"common/{f}", "action": "install",
                                "message": "a shipped common rule file this playbook does not have yet"})
        copies = [rel for _, rel in rule_files(pb)] + [s["opt_in"] for s in sections if s["opt_in"] and os.path.isfile(os.path.join(pb, s["opt_in"]))]
        for rel in copies:
            cur = read(os.path.join(pb, rel))
            origin = recorded_origin(cur)
            if not origin.startswith("dd-playbook/"):
                continue
            src_rel, _, recorded = origin[len("dd-playbook/"):].partition("@")
            src = os.path.join(assets, *src_rel.split("/"))
            if not os.path.isfile(src):
                warn(f"{rel_pb}/{rel}", f"origin {src_rel} is no longer shipped")
                continue
            shipped = digest(read(src))
            if shipped == recorded:
                continue
            edited = digest(cur) != recorded
            refresh.append({"path": f"{rel_pb}/{rel}", "kind": "rules", "source": src_rel,
                            "action": "merge" if edited else "refresh",
                            "message": "a newer shipped version exists" + ("; the team edited this copy" if edited else "")})

    return {"ok": not problems, "problems": problems, "warnings": warnings, "refresh": refresh, "stages": stage_sizes,
            "prefixes": prefixes}


def main(argv=None):
    p = argparse.ArgumentParser(prog="playbook.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, **kw):
        s = sub.add_parser(name, **kw)
        s.add_argument("--playbook", required=True)
        s.add_argument("--repo")
        return s

    s = cmd("init")
    s.add_argument("--assets", required=True)
    s = cmd("install")
    s.add_argument("--assets", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--common", action="store_true")
    g.add_argument("--pack")
    s.add_argument("--enabled", choices=ENABLED)
    s.add_argument("--mode")
    s.add_argument("--refresh", action="store_true")
    s = cmd("section")
    s.add_argument("--name", required=True)
    s.add_argument("--joins")
    s.add_argument("--opt-in", dest="opt_in")
    s.add_argument("--enabled", choices=ENABLED)
    s.add_argument("--mode")
    s.add_argument("--question")
    s = cmd("link")
    s.add_argument("--path", required=True)
    s.add_argument("--stages")
    s.add_argument("--summary")
    s.add_argument("--remove", action="store_true")
    cmd("index")
    s = cmd("select")
    s.add_argument("--stage", required=True)
    s.add_argument("--paths", nargs="*")
    s.add_argument("--ref")
    s = cmd("check")
    s.add_argument("--assets")

    a = p.parse_args(argv)
    a.playbook_arg, a.playbook = a.playbook, os.path.abspath(a.playbook)
    handlers = {"init": cmd_init, "install": cmd_install, "section": cmd_section, "link": cmd_link, "index": cmd_index,
                "select": lambda a: cmd_select_ref(a) if a.ref else cmd_select(a), "check": cmd_check}
    try:
        out = handlers[a.cmd](a)
    except Fail as e:
        print(f"playbook.py {a.cmd}: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"playbook.py {a.cmd}: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2))
    return 1 if a.cmd == "check" and not out["ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
