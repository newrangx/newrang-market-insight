# 뉴랑마켓 인사이트 대시보드

제미나이·뮤즈가 구글 드라이브 `20 AI 에이전트 > 02 리포트·리서치`(폴더 ID `15FCi6YTwheZYTuQASf8ziLlezopkWZUc`)에 저장하는
뉴랑마켓 시장 인사이트 리포트를 날짜별로 모아 보는 정적 대시보드.

- 라이브: https://newrangx.github.io/newrang-market-insight/
- 저장소: https://github.com/newrangx/newrang-market-insight (Public, GitHub Pages `main /`)
- 데이터: `data/reports.json` (화면이 읽는 구조화 데이터), `reports/*.md` (다운로드 원문)

## 화면 구성

1. **날짜 (가운데 정렬)** — 선택한 날짜와 요일을 가운데에 크게 보여 주고, 좌우 화살표로 이전·다음 날짜를 옮긴다. 아래 `다른 날짜 인사이트 선택` 버튼을 누르면 저장된 날짜 목록(백업)을 골라 볼 수 있고, 기기에 있는 백업 JSON 파일도 열 수 있다. 모두 정적 파일이라 추가 AI 사용량은 없다.
2. **오늘의 인사이트 (통합 흐름)** — 기존의 ‘오늘의 핵심’ · ‘채널별 인사이트’ · ‘아카이브’를 한 흐름으로 합쳤다. 시장·경쟁 핵심 → 바로 적용할 실행 → 이번 주 체크 순서로 제미나이·뮤즈 항목을 함께 보여 주고, 항목마다 출처 채널 칩과 `읽었음` · `건너뛰기` 버튼이 붙는다. 읽거나 건너뛴 항목은 화면에서 사라지고 상단 `숨긴 항목` 줄에서 개수 확인·보기·되돌리기가 된다. 상단 채널 필터(전체/제미나이/뮤즈)와 `원문 보기`(드로어, 밀어서 닫기)가 있다.
3. **새 리포트 요청** — 다음 자동 반영 시각, 수동 새로고침, 요청 문구 복사, 드라이브 폴더 링크

읽음·건너뜀 표시는 브라우저 localStorage에 남고 Supabase `dsync.js`(app `market`)로 폰·PC가 합쳐진다.

디자인 기준: 라이트 기본 + 다크 토글, Pretendard, 슬레이트·저채도 톤, 2중 박스·좌측 강조 띠 없이 구분선 + 타이틀, 미사여구 배제.

## 리포트 갱신 방법 (아침 취합 스케줄에서 실행)

```bash
cd /workspace

# 1) 드라이브에서 내려받은 원문을 reports/ 로 복사 (파일명 규칙 고정)
cp downloads/YYYY-MM-DD_제미나이_뉴랑마켓.md projects/newrang-market-insight/reports/
cp downloads/YYYY-MM-DD_뮤즈_뉴랑마켓.md     projects/newrang-market-insight/reports/

# 2) (선택) reports/sources.json 에 파일별 fileId·docUrl·savedAt(ISO, +09:00) 추가

# 3) data/reports.json 다시 생성
cd projects/newrang-market-insight && python3 scripts/build_data.py

# 4) 커밋·푸시 → GitHub Pages 자동 반영 (1분 안팎)
git add -A && git commit -m "뉴랑마켓 인사이트 YYYY-MM-DD 반영" && git push
```

`scripts/build_data.py` 는 두 AI 리포트의 공통 형식(① 시장·경쟁 핵심 ② 바로 적용할 실행 ③ 이번 주 체크)을 파싱한다.
구글 문서에서 내려받으며 생기는 `\[`, `\!`, `~~`, `저장용 파일명:` 꼬리말은 자동으로 정리한다.
파싱 결과가 비면 0이 아닌 종료 코드로 실패하므로, 실패하면 기존 `data/reports.json` 을 덮어쓰지 말고 원인을 적어 보고한다.

## 파일

- `index.html` — 화면(단일 파일, 외부 스크립트 없음 · Pretendard CDN · dsync.js만)
- `data/reports.json` — 날짜별 구조화 데이터 (스키마: `dates[].sources[]`에 `key`·`name`·`savedAt`·`core[]`·`actions[]`·`check`·`raw`)
- `data/archive/YYYY-MM-DD.json` — 날짜별 백업 JSON (`build_data.py`가 자동 생성, `다른 날짜 인사이트 선택`이 읽음)
- `reports/` — 드라이브 원문 `.md`, `sources.json`(fileId·docUrl·savedAt 메타)
- `scripts/build_data.py` — 원문 → `data/reports.json` 빌더
- `preview/` — 라이브 검수 스크린샷
