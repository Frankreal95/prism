"""Director guidance and the Track C blind-review contract."""
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill"


def test_jobs_director_byte_budgets():
    for name, limit in (
        ("cards/jobs-director.md", 4096),
        ("SKILL.md", 12198),
        ("references/launch.md", 6144),
        ("cards/scroll-stage.js", 4096),
    ):
        assert 0 < (SKILL / name).stat().st_size <= limit, name


def test_jobs_director_card_requires_choice_and_subtraction():
    card = (SKILL / "cards/jobs-director.md").read_text(encoding="utf-8")
    for term in ("Insight", "Perfect-Match", "Ruthless Subtraction", "2–3", "零特效",
                 "研报", "浅色陶瓷", "仪器", "1 个主王牌瞬间", "1–2 个辅瞬间",
                 "像素锚点", "CTA", "换品测试", "十分钟记忆", "截屏冲动", "减法测试", "一票否决"):
        assert term in card, term


def test_jobs_director_link_in_node_two():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    node = skill.split("## Node 2", 1)[1].split("## Node 3", 1)[0]
    assert "[导演卡](cards/jobs-director.md)" in node


def test_jobs_director_wear_and_scene_photography_limits():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    rule = next(line for line in skill.splitlines() if "产品佩戴/场景" in line)
    for term in ("可用授权", "生成图", "示意", "禁可识别真人肖像背书", "名人相似", "占位框"):
        assert term in rule, term
    assert "禁真人肖像" not in skill


def test_jobs_director_veto_in_launch_section_seven():
    guide = (SKILL / "references/launch.md").read_text(encoding="utf-8")
    section = guide.split("## 7. 分镜盲审", 1)[1].split("## 8.", 1)[0]
    assert "(../cards/jobs-director.md)" in section
    assert "三问一票否决" in section


def _inspect(tmp_path, page, *options):
    out = tmp_path / "inspect"
    result = subprocess.run(
        [sys.executable, SKILL / "scripts/prism.py", "inspect", page, *options,
         "--viewports", "1280x720", "--out-dir", out],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PRISM_HOME": str(tmp_path / "home")},
    )
    assert result.returncode == 0, result.stderr + result.stdout
    prompt = (out / "review_prompt.md").read_text(encoding="utf-8")
    assert prompt == (out / "inspect_prompt.md").read_text(encoding="utf-8")
    return prompt


def test_jobs_director_storyboard_prompts_require_all_three_and_reject_templates(tmp_path, launch_bundle):
    launch = launch_bundle()
    prompt = _inspect(tmp_path, launch / "index.html", "--storyboard", launch / "storyboard.json",
                      "--assets", launch / "assets.json")
    for term in ("乔布斯三问", "一票否决", "换品测试", "遮掉 Logo", "仍成立则打回",
                 "十分钟记忆", "截屏冲动", "单独成立", "减法测试", "删掉核心创意",
                 "明显变差", "任一答“否”", "禁止 ship", "非发布类话题黑底面积 >50% 打回"):
        assert term in prompt, term


def test_jobs_director_plain_inspect_keeps_reader_review(tmp_path):
    (tmp_path / "delivery").mkdir()
    page = tmp_path / "delivery" / "report.html"
    page.write_text("<!doctype html><h1>Annual report</h1>", encoding="utf-8")
    prompt = _inspect(tmp_path, page)
    assert "五环读者测试" in prompt
    assert "乔布斯三问" not in prompt
    assert "黑底面积" not in prompt
