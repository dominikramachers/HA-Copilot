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
