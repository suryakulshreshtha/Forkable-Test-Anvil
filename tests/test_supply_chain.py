import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_checker():
    spec = importlib.util.spec_from_file_location("check_supply_chain", ROOT / "scripts" / "check_supply_chain.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_this_environment_passes_the_policy():
    checker = load_checker()
    policy = json.loads((ROOT / "supply-chain" / "policy.json").read_text())
    assert checker.check(policy, checker.installed()) == []


def test_packages_visible_from_outside_the_environment_are_reported_not_failed(tmp_path, monkeypatch):
    """A package that is only on sys.path from elsewhere (a tool pre-installed on a CI runner, say)."""
    name = "anvil-outside-env-probe"  # made up, so it can't really be installed anywhere
    dist_info = tmp_path / f"{name.replace('-', '_')}-1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    checker = load_checker()
    policy = json.loads((ROOT / "supply-chain" / "policy.json").read_text())

    assert name not in checker.installed()
    assert checker.outside_environment()[name] == str(tmp_path)
    assert checker.check(policy, checker.installed()) == []


def test_unreviewed_message_says_where_the_package_is():
    checker = load_checker()
    policy = json.loads((ROOT / "supply-chain" / "policy.json").read_text())
    problems = checker.check(policy, {"left-pad-py": {"location": "/somewhere/site-packages"}})
    assert "UNREVIEWED package installed: left-pad-py (at /somewhere/site-packages)" in problems[0]


def test_denied_and_unreviewed_packages_are_caught():
    checker = load_checker()
    policy = json.loads((ROOT / "supply-chain" / "policy.json").read_text())
    fake = {"django": {}, "pymilvus": {}, "qwen-agent": {}, "left-pad-py": {}}
    problems = "\n".join(checker.check(policy, fake))
    assert "DENIED package installed: pymilvus" in problems
    assert "DENIED by name pattern: qwen-agent" in problems
    assert "UNREVIEWED package installed: left-pad-py" in problems


def test_requirements_files_only_list_reviewed_packages():
    checker = load_checker()
    policy = json.loads((ROOT / "supply-chain" / "policy.json").read_text())
    allowed = {checker.normalize(name) for name in policy["allowed_packages"]}
    for file in ("requirements.txt", "requirements-dev.txt", "requirements-postgres.txt"):
        for line in (ROOT / file).read_text().splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-r")):
                continue
            name = checker.normalize(line.split("==")[0].split("[")[0])
            assert name in allowed, f"{name} in {file} is not reviewed"
