"""Build self-contained copies of the launch examples for offline inspection."""
from pathlib import Path
import shutil

import pytest


@pytest.fixture
def launch_bundle(tmp_path):
    root = Path(__file__).resolve().parents[1]

    def bundle(name="launch-valid-dark"):
        folder = shutil.copytree(root / "tests/fixtures/v50" / name, tmp_path / name)
        shutil.copy2(root / "skill/cards/motion.css", folder)
        entry = folder / "index.html"
        entry.write_text(entry.read_text().replace("../../../../skill/cards/motion.css", "motion.css"))
        return folder

    return bundle
