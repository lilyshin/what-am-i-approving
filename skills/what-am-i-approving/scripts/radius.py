"""[영향 범위] 변경 심볼의 호출부 전수 조사."""
import re

import diffq
import gitq
from evidence import Citation, Finding

_TEST_HINTS = ("test", "spec", "__tests__")


def _is_test_path(path):
    lowered = path.lower()
    return any(h in lowered for h in _TEST_HINTS)


def _is_definition_line(content, sym):
    # diffq._SYMBOL_RE가 def/class/fun/func/function/fn 키워드 집합의
    # 단일 출처다 — 여기서 따로 키워드 목록을 복제하지 않고 그 정규식을
    # 그대로 재사용해, 한 줄에서 찾은 첫 정의가 지금 찾는 심볼과 이름이
    # 같은지만 비교한다.
    m = diffq._SYMBOL_RE.search(content)
    return bool(m and m.group(1) == sym)


def _call_re(sym):
    # 실제 호출부만 카운트한다: 심볼 이름 뒤에 (공백 없이 또는 두고) '('가
    # 오는 경우만 "쓰임"으로 본다. import 문("from auth import
    # validate_token")이나 단순 언급은 제외 — 그런 줄은 리뷰어가 확인할
    # 호출부가 아니다. \b...\b 경계 덕분에 --fixed-strings의 부분 문자열
    # 매치 문제(validate_token_v2 등)도 함께 해결된다: '_'는 단어 문자라
    # "token"과 "_v2" 사이에는 경계가 생기지 않는다.
    return re.compile(r"\b{}\b\s*\(".format(re.escape(sym)))


def collect(repo, head, changed_files, symbols, ev, *, hard_cap=50):
    changed = {cf.path for cf in changed_files}
    flagged = 0  # 전체 심볼 합산 카운트 — 심볼별로 리셋하지 않는다
    for sym in sorted(symbols):
        call_re = _call_re(sym)
        raw = gitq.run_git(
            repo,
            ["-c", "core.quotepath=off", "grep", "-n", "--fixed-strings",
             sym, head],
            ok_returncodes=(0, 1))  # git grep은 매치가 없으면 1을 반환한다
        for line in raw.splitlines():
            # 형식: <rev>:<path>:<line>:<content>. content 자체에 콜론이
            # 흔히 들어가므로(파이썬 딕셔너리 리터럴, 슬라이스, 타입 힌트
            # 등) maxsplit=3으로 앞 세 필드만 자르고 나머지는 content로
            # 보존한다 — content를 다시 ":"로 나누면 내용이 깨진다.
            try:
                _, path, lineno, content = line.split(":", 3)
            except ValueError:
                continue
            if _is_definition_line(content, sym):
                continue  # 정의부는 호출부가 아니다 — suppress하지 않고 건너뜀
            if not call_re.search(content):
                continue  # 호출 형태가 아닌 언급(import, 주석 등)은 제외
            if _is_test_path(path):
                ev.suppress("radius", "test file caller",
                            path=path, line=int(lineno), symbol=sym)
                continue
            covered = path in changed
            if not covered:
                flagged += 1
                if flagged > hard_cap:
                    ev.suppress("radius", "over cap",
                                path=path, line=int(lineno), symbol=sym)
                    continue
            ev.add(Finding(
                "radius", "caller",
                "{}:{} uses {}{}".format(
                    path, lineno, sym, " (modified in PR)" if covered else ""),
                flag=not covered,
                citations=[Citation("loc", path=path, line=int(lineno))],
                data={"path": path, "line": int(lineno), "covered": covered},
            ))
