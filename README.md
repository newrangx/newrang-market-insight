# 뉴랑마켓 인사이트 대시보드

제미나이·뮤즈가 구글 드라이브 `20 AI 에이전트 > 02 리포트·리서치`(폴더 ID `15FCi6YTwheZYTuQASf8ziLlezopkWZUc`)에 저장하는
뉴랑마켓 시장 인사이트 리포트를 날짜별로 모아 보는 정적 대시보드.

- 라이브: https://newrangx.github.io/newrang-market-insight/
- 저장소: https://github.com/newrangx/newrang-market-insight (Public, GitHub Pages `main /`)
- 데이터: `data/reports.json` (화면이 읽는 구조화 데이터), `reports/*.md` (다운로드 원문)

## 화면 구성

1. **오늘의 핵심** — 시장·경쟁 핵심(제미나이·뮤즈, 출처 링크·날짜 포함) · 이번 주 체크 · 바로 적용할 실행(상품별 묶음, 실행 문구 복사 버튼)
2. **채널별 인사이트** — 제미나이 / 뮤즈 원문 정리(저장 시각은 얇은 글씨). `원문 보기` → 드로어(밀어서 닫기, 데스크톱은 오른쪽·모바일은 아래로)
3. **날짜별 아카이브** — 날짜 칩·목록으로 날짜를 바꿔 보고, 각 날짜의 원문 드로어를 연다
4. **새 리포트 요청** — 다음 자동 반영 시각, 수동 새로고침, 요청 문구 복사, 드라이브 폴더 링크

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

- `index.html` — 화면(단일 파일, 외부 스크립트 없음 · Pretendard CDN만)
- `data/reports.json` — 날짜별 구조화 데이터 (스키마: `dates[].sources[]`에 `key`·`name`·`savedAt`·`core[]`·`actions[]`·`check`·`raw`)
- `reports/` — 드라이브 원문 `.md`, `sources.json`(fileId·docUrl·savedAt 메타)
- `scripts/build_data.py` — 원문 → `data/reports.json` 빌더
- `preview/` — 라이브 검수 스크린샷
