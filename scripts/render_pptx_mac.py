import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape


def build_fonts_conf(profile_dir: Path, cache_dir: Path) -> Path:
    dirs = [
        "/System/Library/Fonts",
        "/System/Library/Fonts/Supplemental",
        "/Library/Fonts",
        str(Path.home() / "Library/Fonts"),
        "/Applications/LibreOffice.app/Contents/Resources/fonts/truetype",
    ]
    assets_root = Path("/System/Library/AssetsV2/com_apple_MobileAsset_Font8")
    if assets_root.is_dir():
        for folder in assets_root.iterdir():
            if folder.name.endswith(".asset"):
                data = folder / "AssetData"
                if (data / "PingFang.ttc").exists():
                    dirs.append(str(data))

    conf = profile_dir / "fonts.conf"
    xml = (
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
        "<fontconfig>"
        + "".join(f"<dir>{escape(d)}</dir>" for d in dirs if Path(d).exists())
        + f"<cachedir>{escape(str(cache_dir))}</cachedir>"
        + "<alias><family>sans-serif</family><prefer><family>Arial</family><family>PingFang SC</family><family>Hiragino Sans GB</family></prefer></alias>"
        + "<alias><family>PingFang SC</family><prefer><family>PingFang SC</family><family>Hiragino Sans GB</family></prefer></alias>"
        + "</fontconfig>\n"
    )
    conf.write_text(xml, encoding="utf-8")
    return conf


def render_pptx(pptx_path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("slide*.png"):
        old.unlink()
    for old in out_dir.glob("*.pdf"):
        old.unlink()

    cache_dir = Path("/tmp/lo_font_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lo_prof_") as tmp:
        prof = Path(tmp)
        conf = build_fonts_conf(prof, cache_dir)
        env = dict(os.environ)
        env["FONTCONFIG_FILE"] = str(conf)
        env["FONTCONFIG_PATH"] = str(prof)
        subprocess.run(
            [
                "/opt/homebrew/bin/soffice",
                f"-env:UserInstallation={prof.as_uri()}",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out_dir),
                str(pptx_path),
            ],
            env=env,
            check=True,
            timeout=60,
        )
        pdf_path = out_dir / f"{pptx_path.stem}.pdf"
        subprocess.run(
            [
                "/opt/homebrew/bin/pdftoppm",
                "-png",
                "-r",
                "180",
                str(pdf_path),
                str(out_dir / "slide"),
            ],
            env=env,
            check=True,
            timeout=45,
        )
    return sorted(out_dir.glob("slide*.png"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: render_pptx_mac.py <input.pptx> <out_dir>")
    pngs = render_pptx(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    for p in pngs:
        print(p)
