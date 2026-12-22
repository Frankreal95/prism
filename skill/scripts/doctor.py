"""只读检查棱镜 6.1.0 的随附文件及可选工具。"""
import argparse
import ast
import hashlib
from importlib.machinery import PathFinder
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from stat import S_ISREG
from xml.etree import ElementTree

VERSION = "6.1.0"
ROOT = Path(__file__).resolve().parents[1]
STUDIES = tuple(f"studies/{key}.svg" for key in ("arch", "brand", "cloth", "ledger", "signal", "tide"))
SVG = "{http://www.w3.org/2000/svg}"

FILES = (
    "SKILL.md", "references/delivery.md", "scripts/check_core.py", "references/start.md", "references/cases.md", "references/scenes.md",
    "references/studio.md", "references/folio.md", "references/review.md",
    "references/art-direction.md", "references/launch.md", "LICENSE",
    "agents/openai.yaml", "scripts/inspire.py", "scripts/folio.py",
    "scripts/folio.html.in", "scripts/take.py", "scripts/check_table.py",
    "scripts/changes.py", "scripts/audition.py", "scripts/odds.py",
    "scripts/prism.py", "scripts/prism_env.py", "scripts/prism_ledger.py",
    "scripts/prism_color.py", "scripts/prism_review.py", "scripts/prism_assets.py",
    "scripts/prism_lok.py", "scripts/asset_scan.js", "scripts/visual_safety.js",
    "scripts/prism_lib/__init__.py", "scripts/prism_lib/asset_pack.py",
    "scripts/prism_lib/launch_checks.py", "scripts/prism_lib/stage_probe.py",
    "scripts/prism_lib/storyboard.py", "schemas/pack-spec.v1.schema.json",
    "schemas/storyboard.v1.schema.json", "cards/craft-lexicon.yaml",
    "cards/deck-lenses.jsonl", "cards/html-lenses.jsonl", "cards/jobs-director.md",
    "cards/studio-pack.md", "cards/motion.css", "cards/scroll-stage.js",
    "principles/causal-conflicts.jsonl", "principles/causal-diagnostics.jsonl",
    "principles/causal-mechanisms.jsonl", "principles/color-physics.yaml",
    "principles/macro-architecture.yaml", "principles/spatial-typography.yaml",
    "brands/editorial-research.yaml", "brands/institutional-equity.yaml",
    "brands/keynote-signal.yaml", "brands/obsidian-precision.yaml",
) + tuple(f"references/{study}" for study in STUDIES)

CAPABILITIES = {
    "creation": ("构思与创作", ("SKILL.md",), (),
                 "使用已有创作工具，按需阅读材料指引。",
                 "可以直接根据手头材料创作。缺随附指引时可从原分发件恢复。"),
    "case_search": ("离线案例检索", ("scripts/inspire.py",), (),
                    "用 inspire.py 按读者问题搜索随附案例。",
                    "查看 references/cases.md 和可用配图，或直接从真实材料找参考。"),
    "html_folio": ("HTML 离线选稿", ("scripts/folio.py", "scripts/folio.html.in"), (),
                   "用 folio.py 打包自包含 HTML，再在浏览器打开选稿页。",
                   "用本机浏览器逐份打开作品。"),
    "take": ("取回原件", ("scripts/take.py",), (),
             "用 take.py 从选稿页与导出的记录取回原件。",
             "持有选稿页时可通过页面下载原件。"),
    "pptx_preview": ("PPTX 选稿预览", ("scripts/folio.py", "scripts/folio.html.in"),
                     ("libreoffice", "pdftoppm"),
                     "需要 LibreOffice（soffice 或 libreoffice）和 pdftoppm。",
                     "无预览工具时仍可打包下载合格的 PPTX 原件，并用本机演示软件打开。该题暂停记取舍。"),
    "image_folio": ("PNG/JPEG 图片选稿", ("scripts/folio.py", "scripts/folio.html.in"),
                    ("pillow",), "需要 Pillow 校验静态图片。",
                    "用已有图片查看器并排看图。"),
    "numbers": ("结构化核数", ("scripts/check_table.py", "scripts/changes.py"), (),
                "可核对支持的 PPTX 表格，或复算同口径增量。",
                "用原始底表逐项检查数值、单位和期间。"),
    "html_diagnostics": ("HTML 渲染诊断", ("scripts/prism.py", "scripts/prism_env.py",
                         "scripts/prism_color.py", "scripts/prism_ledger.py",
                         "scripts/visual_safety.js"), ("playwright", "pillow"),
                         "需要 Playwright、可启动的 Chromium 和 Pillow。",
                         "本机浏览器手动走读交互，记录未做的自动检查。"),
    "pptx_diagnostics": ("PPTX 结构诊断", ("scripts/prism.py", "scripts/prism_env.py",
                         "scripts/prism_color.py", "scripts/prism_ledger.py"),
                         ("python_pptx", "pillow"),
                         "需要 python-pptx 和 Pillow。像素检查还依赖本机渲染。",
                         "用演示软件回读对象、字体和渲染画面。"),
}


def package_file(root, relative):
    path = root / relative
    if not path.resolve().is_relative_to(root):
        raise ValueError("路径超出随附目录")
    if not S_ISREG(path.stat().st_mode):
        raise ValueError("预期为普通文件")
    return path


def check_file(root, relative):
    result = {"path": relative, "status": "ok"}
    try:
        body = package_file(root, relative).read_text(encoding="utf-8")
        if not body.strip() and relative != "scripts/prism_lib/__init__.py":
            raise ValueError("文件为空")
        if relative.endswith(".py"):
            ast.parse(body)
        elif relative.endswith(".json"):
            json.loads(body)
        elif relative.endswith(".jsonl"):
            for line in body.splitlines():
                if line.strip():
                    json.loads(line)
        elif relative.endswith(".svg"):
            drawing = ElementTree.fromstring(body)
            view_box = [float(value) for value in re.split(r"[\s,]+", drawing.get("viewBox", "").strip()) if value]
            if (drawing.tag != SVG + "svg" or len(view_box) != 4
                    or not all(map(math.isfinite, view_box)) or min(view_box[2:]) <= 0
                    or not (drawing.findtext(SVG + "title") or "").strip() or len(drawing) < 2):
                raise ValueError("SVG 缺少画布、标题或内容")
        elif relative == "references/scenes.md" and not all(study in body for study in STUDIES):
            raise ValueError("场景说明未引用全部配图")
        elif relative == "SKILL.md" and not body.startswith("---\n"):
            raise ValueError("缺少 Skill 元数据")
        elif relative == "scripts/folio.html.in" and body.count("/*PAYLOAD*/") != 1:
            raise ValueError("选稿模板缺少唯一的数据插入位置")
    except FileNotFoundError:
        result.update(status="missing", message="文件缺失")
    except (UnicodeError, SyntaxError, ValueError, OSError, RuntimeError) as error:
        result.update(status="invalid", message=f"无法通过内容检查（{type(error).__name__}）")
    return result


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def record_shape(row):
    fields = ("id", "title", "source", "move", "risk", "kind", "when")
    if not isinstance(row, dict) or not all(nonempty_text(row.get(k)) for k in fields):
        return False
    if row["kind"] not in ("public", "experiment", "reader"):
        return False
    return all(isinstance(row.get(k), list) and row[k] and all(map(nonempty_text, row[k]))
               for k in ("triggers", "media"))


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_case_image(root, image):
    if not isinstance(image, dict):
        raise ValueError("配图条目结构异常")
    name, digest = image.get("file"), image.get("sha256")
    if not isinstance(name, str) or not name.startswith("pairs/") or "\\" in name or ":" in name:
        raise ValueError("配图路径须位于 references/pairs/")
    path = PurePosixPath(name)
    if ".." in path.parts:
        raise ValueError("配图路径不可回溯目录")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("缺少有效的配图 SHA-256")
    local = package_file(root, "references/" + name)
    if not local.resolve().is_relative_to((root / "references" / "pairs").resolve()):
        raise ValueError("配图路径须位于 references/pairs/")
    if file_sha256(local) != digest:
        raise ValueError("配图 SHA-256 不匹配")


def check_cases(root):
    result = {"path": "references/cases.json", "status": "ok", "index_status": "ok",
              "records": 0, "images": 0, "verified_images": 0, "issues": []}
    try:
        path = package_file(root, result["path"])
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not rows:
            raise ValueError("案例索引须为非空列表")
    except FileNotFoundError:
        result.update(status="missing", index_status="missing", issues=["案例索引缺失"])
        return result
    except (ValueError, OSError, RuntimeError):
        result.update(status="invalid", index_status="invalid", issues=["案例索引无法读取或解析"])
        return result

    result["records"] = len(rows)
    ids = set()
    for row_number, row in enumerate(rows, 1):
        prefix = f"案例第 {row_number} 条"
        if not record_shape(row):
            result["issues"].append(f"{prefix}的字段结构异常")
            result["index_status"] = "invalid"
            continue
        if row["id"] in ids:
            result["issues"].append(f"{prefix}的 ID 重复")
            result["index_status"] = "invalid"
        ids.add(row["id"])
        fields = {key: value for key, value in row.items() if key != "record_sha256"}
        canonical = json.dumps(fields, sort_keys=True, ensure_ascii=False)
        try:
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        except UnicodeError:
            digest = None
        if digest is None or digest != row.get("record_sha256"):
            result["issues"].append(f"{prefix}的记录 SHA-256 不匹配")
            result["index_status"] = "invalid"
        images = row.get("images", [])
        if not isinstance(images, list):
            result["issues"].append(f"{prefix}的配图字段须为列表")
            result["index_status"] = "invalid"
            continue
        for image_number, image in enumerate(images, 1):
            result["images"] += 1
            try:
                check_case_image(root, image)
            except FileNotFoundError:
                result["issues"].append(f"{prefix}配图 {image_number} 缺失")
            except (ValueError, OSError, RuntimeError):
                # Only list known in-package paths. A damaged index may contain arbitrary data.
                name = image.get("file") if isinstance(image, dict) else None
                label = f"（{name}）" if isinstance(name, str) and re.fullmatch(
                    r"pairs/[\w.-]+\.(?:png|jpe?g)", name, re.IGNORECASE) else ""
                result["issues"].append(f"{prefix}配图 {image_number}{label} 无法通过路径或 SHA-256 检查")
            else:
                result["verified_images"] += 1
    if result["issues"]:
        result["status"] = "invalid"
    return result


def dependencies():
    found = {}
    modules = {"pillow": ("Pillow", "PIL"), "playwright": ("Playwright", "playwright"),
               "python_pptx": ("python-pptx", "pptx"), "pyyaml": ("PyYAML", "yaml"),
               "jsonschema": ("jsonschema", "jsonschema")}
    for key, (name, module) in modules.items():
        try:
            present = PathFinder.find_spec(module) is not None
        except (ImportError, OSError, ValueError):
            status = "unchecked"
        else:
            status = "found" if present else "not_found"
        found[key] = {"name": name, "status": status, "check": "module_location"}
    for key, name, commands in (
        ("libreoffice", "LibreOffice", ("soffice", "libreoffice")),
        ("pdftoppm", "pdftoppm", ("pdftoppm",)),
    ):
        present = any(shutil.which(command) for command in commands)
        found[key] = {"name": name, "status": "found" if present else "not_found", "check": "path"}
    found["chromium"] = {"name": "Chromium", "status": "unchecked", "check": "none"}
    return found


def inspect(root):
    files = [check_file(root, relative) for relative in FILES]
    unusable = {item["path"] for item in files if item["status"] != "ok"}
    cases = check_cases(root)
    available = dependencies()
    python_ok = sys.version_info >= (3, 10)
    capabilities = {}
    for key, (name, required_files, probes, detail, fallback) in CAPABILITIES.items():
        missing_files = [p for p in required_files if p in unusable]
        missing_deps = [p for p in probes if available[p]["status"] == "not_found"]
        if not python_ok and key != "creation":
            status = "limited"
        elif missing_files or missing_deps or (key == "case_search" and cases["status"] != "ok"):
            status = "limited"
        else:
            status = "unchecked_runtime" if probes else "available"
        capabilities[key] = {"name": name, "status": status, "files_unusable": missing_files,
                             "dependencies_not_found": missing_deps, "detail": detail,
                             "fallback": fallback}
    exit_code = int(bool(unusable) or cases["status"] != "ok" or not python_ok)
    return {
        "version": VERSION, "schema_version": 1, "status": "degraded" if exit_code else "ok", "exit_code": exit_code,
        "python": {"version": ".".join(map(str, sys.version_info[:3])), "supported": python_ok},
        "files": files, "cases": cases, "dependencies": available, "capabilities": capabilities,
        "verification": [
            "随附文件检查可读性及部分内容结构。场景包含 SVG 结构检查，案例核对包内记录与图片 SHA-256。",
            "依赖只查模块位置或当前 PATH。未实际导入第三方包、启动 Chromium 或运行外部工具。",
            "字体、渲染、交互和创作品质未验证。公开案例来源未联网核验。",
            "PyYAML 用于品牌配置，jsonschema 用于部分合同校验。按命令需要选用。",
        ],
    }


def human_report(report):
    lines = [f"棱镜 {VERSION} 自检 | {'随附内容有降级' if report['exit_code'] else '随附内容检查通过'}"]
    python = report["python"]
    lines.append(f"Python {python['version']}（{'符合 Python 3.10+' if python['supported'] else '需要 Python 3.10+'}）")
    files = report["files"]
    lines.append(f"随附文件 {sum(item['status'] == 'ok' for item in files)}/{len(files)}")
    lines.extend(f"  {item['path']}：{item['message']}" for item in files if item["status"] != "ok")
    cases = report["cases"]
    lines.append(f"案例 {cases['records']} 条，配图校验 {cases['verified_images']}/{cases['images']}")
    lines.extend(f"  {issue}" for issue in cases["issues"])
    labels = {"available": "文件就绪", "unchecked_runtime": "待实跑", "limited": "可降级"}
    dep_labels = {"found": "已定位", "not_found": "未发现", "unchecked": "未验证"}
    for row in report["capabilities"].values():
        lines.append(f"  [{labels[row['status']]}] {row['name']} · {row['detail']}")
        missed = row["dependencies_not_found"]
        if missed:
            lines.append("    未发现 " + "、".join(report["dependencies"][key]["name"] for key in missed))
        if row["status"] != "available":
            lines.append("    " + row["fallback"])
    lines.append("可选依赖 · " + "，".join(f"{dep['name']} {dep_labels[dep['status']]}"
                                             for dep in report["dependencies"].values()))
    lines.extend(report["verification"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="退出码 0 检查通过，1 随附内容或 Python 版本异常，2 参数错误。")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出检查结果")
    args = parser.parse_args()
    report = inspect(ROOT)
    # Redirected output may use a legacy code page. JSON stays parseable there.
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        sys.stdout.reconfigure(errors="replace")
        print(human_report(report))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
