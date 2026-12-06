"""Release-Skript ``tools/release.py``: Die Version wird erst beim Veröffentlichen gewählt, Pull Requests tragen keine."""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("release_tool", ROOT / "tools" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

FILES = ["copilot/config.yaml", "copilot/CHANGELOG.md", "copilot/DOCS.md", "copilot/app/news.json", "copilot/app/news-next.json"]
ITEM = {"de": {"title": "Neu", "text": "Ich kann etwas Neues."}, "en": {"title": "New", "text": "I can do something new."}}


@pytest.fixture
def repo(tmp_path):
    for name in FILES:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, target)
    (tmp_path / "copilot/app/news-next.json").write_text(json.dumps([ITEM]), encoding="utf-8")
    changelog = tmp_path / "copilot/CHANGELOG.md"
    if "## Unveröffentlicht" not in changelog.read_text(encoding="utf-8"):  # Stand ohne offene Änderungen
        changelog.write_text(changelog.read_text(encoding="utf-8").replace("# Änderungen\n", "# Änderungen\n\n## Unveröffentlicht\n\n- Etwas.\n", 1), encoding="utf-8")
    return tmp_path


def current(repo):
    import re
    return re.search(r'^version: "(.*)"$', (repo / "copilot/config.yaml").read_text(encoding="utf-8"), re.M).group(1)


def test_release_sets_the_chosen_version_everywhere(repo):
    old = current(repo)
    major, minor, _ = old.split(".")
    new = f"{major}.{int(minor) + 1}.0"
    for path, text in release.plan(new, repo).items():
        path.write_text(text, encoding="utf-8")
    assert current(repo) == new
    assert f"**Stand: {new}.**" in (repo / "copilot/DOCS.md").read_text(encoding="utf-8")
    changelog = (repo / "copilot/CHANGELOG.md").read_text(encoding="utf-8")
    assert f"\n## {new}\n" in changelog and "## Unveröffentlicht" not in changelog
    news = json.loads((repo / "copilot/app/news.json").read_text(encoding="utf-8"))
    assert news[0] == {"version": new, "items": [ITEM]}
    assert json.loads((repo / "copilot/app/news-next.json").read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("version", ["abc", "1.2", "v0.99.0", "0.0.1"])
def test_release_refuses_bad_or_lower_versions(repo, version):
    with pytest.raises(ValueError):
        release.plan(version, repo)


def test_release_needs_news_and_a_pending_section(repo):
    (repo / "copilot/app/news-next.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="news-next"):
        release.plan("99.0.0", repo)
    (repo / "copilot/app/news-next.json").write_text(json.dumps([ITEM]), encoding="utf-8")
    changelog = repo / "copilot/CHANGELOG.md"
    changelog.write_text(changelog.read_text(encoding="utf-8").replace("## Unveröffentlicht", "## Etwas anderes"), encoding="utf-8")
    with pytest.raises(ValueError, match="Unveröffentlicht"):
        release.plan("99.0.0", repo)


def test_check_mode_writes_nothing_and_a_real_run_writes(repo, capsys):
    before = {name: (repo / name).read_text(encoding="utf-8") for name in FILES}
    assert release.main(["99.0.0", "--check"], repo) == 0
    assert "würde ändern" in capsys.readouterr().out
    assert before == {name: (repo / name).read_text(encoding="utf-8") for name in FILES}
    assert release.main(["99.0.0"], repo) == 0 and current(repo) == "99.0.0"
    assert release.main(["99.0.0"], repo) == 1  # nicht noch einmal (Version nicht höher)


def test_bump_picks_the_next_number():
    assert release.bumped("0.70.2", "patch") == "0.70.3"
    assert release.bumped("0.70.2", "minor") == "0.71.0"
    assert release.bumped("0.70.2", "major") == "1.0.0"
    with pytest.raises(ValueError):
        release.bumped("0.70.2", "huge")


def test_bump_and_version_are_exclusive_and_print_only_reads(repo, capsys):
    assert release.main([], repo) == 1 and release.main(["1.0.0", "--bump", "minor"], repo) == 1
    capsys.readouterr()
    old = current(repo)
    before = {name: (repo / name).read_text(encoding="utf-8") for name in FILES}
    assert release.main(["--bump", "minor", "--print-version"], repo) == 0
    assert capsys.readouterr().out.strip() == release.bumped(old, "minor")
    assert before == {name: (repo / name).read_text(encoding="utf-8") for name in FILES}  # --print-version schreibt nichts
    assert release.main(["--bump", "patch"], repo) == 0 and current(repo) == release.bumped(old, "patch")


def test_empty_news_get_a_general_entry_only_on_request(repo):
    (repo / "copilot/app/news-next.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="fallback-news"):
        release.plan("99.0.0", repo)
    files = release.plan("99.0.0", repo, fallback_news=True)
    news = json.loads(files[repo / "copilot/app/news.json"])
    assert news[0]["version"] == "99.0.0" and news[0]["items"] == release.FALLBACK_NEWS
    for item in release.FALLBACK_NEWS:  # gleiche Regeln wie alle Neuerungen
        for lang in ("de", "en"):
            assert 0 < len(item[lang]["title"]) <= 40 and 0 < len(item[lang]["text"]) <= 220


def test_release_workflows_fit_together():
    """Der Klick-Workflow legt Version und Release an und ruft das Signieren auf; das Signieren bleibt auch einzeln startbar."""
    import yaml

    flows = ROOT / ".github" / "workflows"
    once = yaml.safe_load((flows / "release.yml").read_text(encoding="utf-8"))
    sign = yaml.safe_load((flows / "release-agent.yml").read_text(encoding="utf-8"))
    triggers = once.get("on") or once[True]
    assert list(triggers) == ["workflow_dispatch"]
    assert once["jobs"]["sign"]["uses"] == "./.github/workflows/release-agent.yml" and once["jobs"]["sign"]["needs"] == "prepare"
    assert once["jobs"]["sign"]["with"]["tag"] == "${{ needs.prepare.outputs.tag }}" and once["jobs"]["sign"]["secrets"] == "inherit"
    sign_triggers = sign.get("on") or sign[True]
    assert {"release", "workflow_dispatch", "workflow_call"} <= set(sign_triggers)
    assert sign_triggers["workflow_call"]["inputs"]["tag"]["required"] is True
    text = (flows / "release.yml").read_text(encoding="utf-8")
    assert "secrets.RELEASE_TOKEN" in text and "tools/release.py" in text and "--fallback-news" in text
    # Das Release entsteht mit dem Standard-Token, sonst liefe das Signieren zusätzlich über das Release-Ereignis ein zweites Mal
    assert "GH_TOKEN: ${{ github.token }}" in text
