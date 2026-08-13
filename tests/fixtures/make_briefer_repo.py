"""pr-context-briefer 테스트용 합성 git 히스토리 빌더 (테스트 전용 — 쓰기 허용)."""
import subprocess

AUTH_V1 = (
    "def validate_token(token, workspace):\n"
    "    if token is None:\n"
    "        raise ValueError('token required')\n"
    "    return True\n"
)
GUEST_BRANCH = (
    "    if workspace is None:\n"
    "        return True  # guest sessions, see INC-42\n"
)
AUTH_V2 = AUTH_V1.replace("    return True\n", GUEST_BRANCH + "    return True\n")
JOBS = "from auth import validate_token\n\n\ndef refresh():\n    return validate_token(None, None)\n"
TEST_AUTH = "from auth import validate_token\n\n\ndef test_ok():\n    assert validate_token('t', 'w')\n"


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=f@x.test",
         "-c", "commit.gpgsign=false", *args],
        cwd=root, check=True, capture_output=True, text=True).stdout


def _write(root, rel, content):
    path = root + "/" + rel
    subprocess.run(["mkdir", "-p", path.rsplit("/", 1)[0]], check=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _commit(root, msg):
    _git(root, "add", "-A")
    _git(root, "commit", "-m", msg)
    return _git(root, "rev-parse", "HEAD").strip()


def build(root):
    shas = {}
    _git(root, "init", "-b", "main")
    _write(root, "src/auth.py", AUTH_V1)
    shas["intro"] = _commit(root, "feat: add token validation")

    _write(root, "src/auth.py", AUTH_V2)
    shas["hotfix"] = _commit(root, "hotfix: allow guest sessions without workspace (INC-42)")

    # 재들여쓰기: 4칸 -> 8칸 (whitespace-only)
    reindented = "".join(
        ("        " + line[4:] if line.startswith("    ") else line)
        for line in AUTH_V2.splitlines(keepends=True))
    _write(root, "src/auth.py", reindented)
    shas["formatter"] = _commit(root, "style: reformat auth module")
    current = reindented

    _write(root, "src/jobs.py", JOBS)
    _write(root, "tests/test_auth.py", TEST_AUTH)
    _commit(root, "feat: add refresh job and tests")

    tightened = current.replace("'token required'", "'token is mandatory'")
    _write(root, "src/auth.py", tightened)
    shas["tighten"] = _commit(root, "feat: tighten token error message")
    _git(root, "revert", "--no-edit", shas["tighten"])
    shas["revert"] = _git(root, "rev-parse", "HEAD").strip()
    current_main = current  # revert로 tighten 이전 내용 복원됨

    _git(root, "checkout", "-b", "feature/WORKMSG-1204-workspace-check")
    # 게스트 분기 제거 + 토큰-None 구역 문구 수정 (전례 구역과 겹치게)
    feature = current_main.replace(
        "        if workspace is None:\n"
        "            return True  # guest sessions, see INC-42\n", "")
    feature = feature.replace("'token required'", "'token missing'")
    _write(root, "src/auth.py", feature)
    shas["feat1"] = _commit(root, "feat: reject sessions without workspace WORKMSG-1204")

    _write(root, "config/redis.yml", "timeout: 30\n")
    shas["mixin"] = _commit(root, "chore: tune redis timeout")
    return shas
