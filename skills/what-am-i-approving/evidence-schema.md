# evidence.json 스키마

`gather.py`가 쓰고 LLM이 읽고 `render.py`가 인용을 집행하는 유일한 매개체.
이 문서는 실제 구현(`evidence.py` + 4개 수집기)을 그대로 옮긴 것이며,
설계 스펙과 표현이 다르면 이 문서와 코드가 진실이다.

## 최상위 구조

```json
{
  "meta": { ... },
  "findings": [ { ... }, ... ],
  "suppressed": [ { ... }, ... ]
}
```

| 키 | 타입 | 설명 |
|---|---|---|
| `meta` | object | 실행 메타데이터. 아래 표 |
| `findings` | Finding[] | 브리핑 소재. 순서는 수집기 실행 순서(intent → shape → radius → precedent)를 따름 |
| `suppressed` | Suppressed[] | 관문에서 탈락한 항목 + 사유 (디버깅용, 브리핑에는 안 들어감) |

### `meta` 필드

| 키 | 타입 | 설명 |
|---|---|---|
| `mode` | `"pr"` \| `"local"` | `gh pr view` 응답을 얻었으면 `"pr"`, 못 얻었으면(`gh` 없음/PR 아님/`--pr` 미지정) `"local"` |
| `base` | string | base 커밋 sha (merge-base 해석 결과) |
| `head` | string | head 커밋 sha |
| `shallow` | boolean | `git rev-parse --is-shallow-repository` 결과 |
| `coverage` | string | 파일 캡(60개) 초과 시 `"analyzed {N} of {M} files"`, 아니면 `""` |
| `precedent` | object | `{ "commits_scanned": int, "reverts": int, "window_months": int }` — precedent 수집기가 항상 채움 |

## Finding

| 필드 | 타입 | 설명 |
|---|---|---|
| `section` | string | `"intent"` \| `"shape"` \| `"radius"` \| `"precedent"` 중 하나. 이 값이 아니면 `Evidence.add`가 예외 발생 |
| `kind` | string | 섹션별 finding 종류 (아래 표) |
| `summary` | string | 사람이 읽는 한 줄 서술. render.py의 스켈레톤이 그대로 씀 |
| `flag` | boolean | `true`면 브리핑에서 ⚠️로 렌더링 대상 |
| `citations` | Citation[] | `flag=true`면 반드시 비어있지 않아야 함 (아래 불변식) |
| `data` | object | kind별로 모양이 다른 원재료. LLM이 브리핑 문장을 짤 때 참조 |

### 섹션 × kind × data

| section | kind | 발생 개수 | flag 조건 | citations | data 키 |
|---|---|---|---|---|---|
| `intent` | `intent_data` | 실행당 정확히 1개 | 항상 `false` | 항상 `[]` | `branch`(str), `tickets`(str[], 정렬된 유니크 티켓ID), `commit_subjects`(str[]), `changed_files`(str[], 경로), `pr_title`(str, gh 정보 없으면 `""`), `pr_body`(str), `linked_issues`(int[], PR에 연결된 이슈 번호) |
| `shape` | `intro` | (파일, 진짜 도입 커밋) 쌍마다 1개 | subject+body가 fix/hotfix/bugfix/bug/incident/patch/revert 또는 핫픽스/장애/긴급/버그에 매치하면 `true` | `[Citation(commit, sha=intro_sha), Citation(loc, path=old_path, line=start)]` | `intro_sha`(str, full sha), `subject`(str), `tickets`(str[], 도입 커밋 메시지에서 추출) |
| `radius` | `caller` | 변경 심볼의 호출부(테스트 경로 제외)마다 1개 | `covered`가 `false`일 때 (호출부가 이번 PR이 건드린 파일 밖) | `[Citation(loc, path=path, line=line)]` | `path`(str), `line`(int), `covered`(bool, 호출부가 PR 변경 파일 안이면 true) |
| `precedent` | `revert` | 스캔 창(기본 24개월) 내 겹치는 라인 이력의 revert/핫픽스 커밋마다 1개 | 항상 `true` | `[Citation(commit, sha=revert_sha)]`, 본문에 40자리 full sha로 `This reverts commit <sha>`가 있으면 `Citation(commit, sha=reverted_sha)` 추가 | `revert_sha`(str), `reverted_sha`(str, 파싱 안 되면 `""`), `path`(str, old_path) |

## Citation

| 필드 | 타입 | 설명 |
|---|---|---|
| `kind` | `"commit"` \| `"loc"` | 인용 종류 |
| `sha` | string | `kind="commit"`일 때만 채워짐. full sha |
| `path` | string | `kind="loc"`일 때만 채워짐 |
| `line` | int | `kind="loc"`일 때만 채워짐 |

`label()`: `kind="commit"`이면 `sha[:7]`, `kind="loc"`이면 `"{path}:{line}"`.
`render.py check`는 브리핑의 ⚠️ 줄마다 이 라벨(짧은 sha 또는 path:line)이
등장하는지로 인용 유무를 판정한다.

## Suppressed

| 필드 | 타입 | 설명 |
|---|---|---|
| `section` | string | 탈락이 일어난 섹션 |
| `reason` | string | 탈락 사유 (자유 문자열, 아래는 구현에 실재하는 값들) |
| `data` | object | 사유별로 다른 부가 정보 |

실제 발생하는 `(section, reason)`과 `data` 키:

| section | reason | data 키 |
|---|---|---|
| `shape` | `new file has no prior history` | `path` |
| `shape` | `pure addition` | `path`, `line` |
| `shape` | `over file cap` | `path` (gather.py의 파일 캡 초과분) |
| `radius` | `test file caller` | `path`, `line`, `symbol` |
| `radius` | `over cap` | `path`, `line`, `symbol` |

## 불변식

- **`flag=true` ⇒ `citations`가 비어있지 않다.** `Evidence.add`가 이를
  기계적으로 강제한다(위반 시 `ValueError`) — evidence.json에 인용 없는
  ⚠️ 후보가 아예 존재할 수 없다.
- 역은 성립하지 않는다: `flag=false`인 finding도 citations를 가질 수
  있다(예: `radius`의 `covered=true` 호출부, `shape`의 비-fix 도입 커밋).
  citation은 ⚠️ 줄을 뒷받침하기 위해서만 존재하는 게 아니라, `render.py
  check`가 검사하는 것은 어디까지나 브리핑 텍스트의 ⚠️ 줄이지 evidence.json
  자체의 flag가 아니다 — LLM이 flag=false인 항목을 근거로 ⚠️ 문장을 쓰면
  그 문장에도 동일하게 인용이 필요하다.
- `SECTIONS = ("intent", "shape", "radius", "precedent")` 순서가 브리핑
  섹션 순서(의도/배경/영향 범위/전례)와 동일하다.
