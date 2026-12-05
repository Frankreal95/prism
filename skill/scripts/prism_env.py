"""Read-only capability discovery and local user preferences."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile

PROVIDERS = ("host", "local-image", "licensed", "unset")


def state_home():
    location = Path(os.environ.get("PRISM_HOME") or Path.home() / ".prism").expanduser().resolve()
    install = Path(__file__).resolve().parents[1]
    if location == install or install in location.parents:
        raise ValueError("Choose a PRISM_HOME outside the skill installation.")
    return location


def settings(home):
    path = home / "preferences.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or any(not isinstance(v, str) for v in data.values()):
        raise ValueError(f"{path.name} must contain an object of string settings")
    if data.get("image_provider", "unset") not in PROVIDERS:
        raise ValueError("image_provider must be one of " + ", ".join(PROVIDERS))
    return data


def runtime_hint():
    names = {"workbuddy": "WorkBuddy", "antigravity": "Antigravity", "cursor": "Cursor",
             "claude": "Claude Code", "codex": "Codex"}
    def identify(hint):
        return next((label for token, label in names.items() if token in hint.casefold()), None)

    explicit = identify(os.environ.get("PRISM_RUNTIME", ""))
    if explicit:
        return explicit
    # Session markers identify the active tool even inside a parent editor with other tools configured.
    markers = (("CODEX_THREAD_ID", "Codex"), ("CODEX_SESSION_ID", "Codex"), ("CLAUDECODE", "Claude Code"),
               ("CLAUDE_CODE_ENTRYPOINT", "Claude Code"), ("WORKBUDDY_AGENT", "WorkBuddy"),
               ("CURSOR_AGENT", "Cursor"), ("ANTIGRAVITY_AGENT", "Antigravity"))
    for key, label in markers:
        if os.environ.get(key):
            return label
    terminal = identify(os.environ.get("TERM_PROGRAM", ""))
    if terminal:
        return terminal
    if shutil.which("ps"):
        parent = subprocess.run(["ps", "-o", "comm=", "-p", str(os.getppid())], capture_output=True, text=True)
        if parent.returncode == 0:
            host = identify(parent.stdout)
            if host:
                return host
    return next((host for key in os.environ if (host := identify(key)) and os.environ[key]), "unknown")


def probe(home):
    deps = {name: importlib.util.find_spec(module) is not None for name, module in (
        ("playwright", "playwright"), ("python-pptx", "pptx"), ("Pillow", "PIL"),
        ("PyYAML", "yaml"), ("jsonschema", "jsonschema"))}
    deps["chromium"] = False
    if deps["playwright"]:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            deps["chromium"] = Path(pw.chromium.executable_path).is_file()
    deps.update(libreoffice=bool(shutil.which("soffice") or shutil.which("libreoffice")),
                pdftoppm=bool(shutil.which("pdftoppm")), node=bool(shutil.which("node")))
    roots = [Path.home() / host / "skills" for host in (".claude", ".agents", ".codex")]
    image_skills = sorted({Path(skill).name for root in roots
                           for skill in ("local-image", "imagegen", ".system/imagegen", "higgsfield")
                           if (root / skill / "SKILL.md").is_file()})
    host = runtime_hint()
    provider = settings(home).get("image_provider", "unset")
    if provider != "unset":
        route, basis = provider, "saved preference"
    elif "local-image" in image_skills:
        route, basis = "local-image", "installed skill"
    elif "imagegen" in image_skills or host in {"Codex", "WorkBuddy", "Antigravity"}:
        route, basis = "host", "installed skill" if "imagegen" in image_skills else "runtime hint"
    else:
        route, basis = "licensed", "source licensed imagery"
    return {"dependencies": deps, "runtime": host, "image_skills": image_skills, "image_provider": provider,
            "image_route": {"provider": route, "basis": basis},
            "api_keys": {key: bool(os.environ.get(key)) for key in ("OPENAI_API_KEY", "GEMINI_API_KEY")},
            "watermark_caution": "Check host-generated image corners for a watermark." if host == "WorkBuddy" else None}


def add_parsers(subs):
    subs.add_parser("env", help="Probe local capabilities without launching a browser").add_argument("--json", action="store_true")
    prefs = subs.add_parser("pref", help="Manage local preferences").add_subparsers(dest="operation", required=True)
    prefs.add_parser("list").add_argument("--scope")
    set_pref = prefs.add_parser("set")
    set_pref.add_argument("key")
    set_pref.add_argument("value")
    prefs.add_parser("unset").add_argument("key")
    add = prefs.add_parser("add")
    add.add_argument("text")
    add.add_argument("--scope", required=True)
    add.add_argument("--evidence")


def preferences(args, home):
    log = home / "preferences.jsonl"
    if args.operation == "list":
        entries = []
        if log.exists():
            with log.open(encoding="utf-8") as stream:
                for line in stream:
                    entry = json.loads(line)
                    if args.scope is None or entry["scope"] == args.scope:
                        entries.append(entry)
        return {"settings": settings(home), "preferences": entries}
    if args.operation == "add":
        if not args.text.strip() or not args.scope.strip():
            raise ValueError("Preference text and scope must contain text.")
        entry = {"text": args.text.strip(), "scope": args.scope.strip()}
        if args.evidence is not None:
            entry["evidence"] = args.evidence
        home.mkdir(parents=True, exist_ok=True)
        with log.open("ab") as stream:
            stream.write((json.dumps(entry, ensure_ascii=False) + "\n").encode())
        return {"preference": entry}
    if not re.fullmatch(r"[\w.-]+", args.key):
        raise ValueError("Use a non-empty setting name without spaces.")
    if args.operation == "set" and args.key == "image_provider" and args.value not in PROVIDERS:
        raise ValueError("image_provider must be one of " + ", ".join(PROVIDERS))
    home.mkdir(parents=True, exist_ok=True)
    # Serialize the read/modify/replace across CLI processes on all supported platforms.
    lock = sqlite3.connect(home / ".preferences.lock")
    try:
        lock.execute("BEGIN IMMEDIATE")
        data = settings(home)
        if args.operation == "set":
            data[args.key] = args.value
        else:
            if args.key not in data:
                raise ValueError(f"No saved setting named {args.key!r}.")
            del data[args.key]
        tmp = tempfile.NamedTemporaryFile(dir=home, delete=False)
        try:
            with tmp:
                tmp.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())
            Path(tmp.name).replace(home / "preferences.json")
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    finally:
        lock.close()
    return {"settings": data}
