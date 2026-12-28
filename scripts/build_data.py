#!/usr/bin/env python3
"""뉴랑마켓 인사이트 대시보드 데이터 빌더.

reports/ 폴더에 있는 `YYYY-MM-DD_제미나이_뉴랑마켓.md` · `YYYY-MM-DD_뮤즈_뉴랑마켓.md` 를
읽어 화면이 쓰는 data/reports.json 을 만든다.

사용법 (프로젝트 루트 기준):
    python3 scripts/build_data.py

- reports/sources.json 에 파일별 fileId·docUrl·savedAt(ISO, +09:00)을 적어 두면 함께 반영한다(선택).
- 두 AI 리포트의 형식(① 시장·경쟁 핵심 ② 바로 적용할 실행 ③ 이번 주 체크)을 전제로 파싱한다.
- 파싱 결과가 비어 있으면 조용히 넘기지 않고 0이 아닌 종료 코드로 알린다.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
SOURCES_FILE = REPORTS_DIR / "sources.json"
OUT_FILE = ROOT / "data" / "reports.json"
ARCHIVE_DIR = ROOT / "data" / "archive"
KST = timezone(timedelta(hours=9))

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

SOURCE_KINDS = [
    ("gemini", "제미나이", "_제미나이_뉴랑마켓.md"),
    ("muse", "뮤즈", "_뮤즈_뉴랑마켓.md"),
]

# 표기가 조금씩 달라도 같은 상품으로 묶는다.
PRODUCT_RULES = [
    (("자석상장",), "미니 자석상장"),
    (("핀버튼", "핀뱃지"), "핀버튼·핀뱃지"),
    (("포토마그넷",), "포토마그넷"),
]


def clean_text(text: str) -> str:
    """구글 문서 내려받기에서 생기는 이스케이프와 저장용 꼬리말을 정리한다."""
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    # \[ \] \! \_ \~ \> \< \" 등 구글 Docs 가 붙인 백슬래시 제거
    text = re.sub(r"\\([\[\]!_~<>*`#+\-.(){}|])", r"\1", text)
    text = text.replace("~~", "~")
    # '저장용 파일명: ...' 꼬리말 제거
    text = re.sub(r"\s*저장용 파일명\s*:?[^\n]*", "", text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return text.strip()


# 내부 단가(원가) 숫자는 고객용 대시보드에 노출하지 않는다. (예: '원가 300원·', ', 원가 500원')
COST_STRIP_PATTERNS = [
    re.compile(r"원가\s*\d[\d,]*\s*원\s*[·,]\s*"),
    re.compile(r"\s*[·,]\s*원가\s*\d[\d,]*\s*원"),
    re.compile(r"원가\s*\d[\d,]*\s*원"),
]


def strip_internal_cost(text: str) -> str:
    out = text if text is not None else ""
    for pat in COST_STRIP_PATTERNS:
        out = pat.sub("", out)
    # 원가 표기를 지운 뒤 빈 괄호만 남는 경우(예: '추가()') 정리
    out = re.sub(r"\s*\(\s*\)", "", out)
    return out


def strip_cost_report(rep: dict) -> dict:
    """파싱 결과의 모든 표시 문자열과 원문에서 내부 '원가 N원' 표기를 뺀다."""
    for c in rep.get("core", []):
        for k in ("text", "source", "date", "figure"):
            c[k] = strip_internal_cost(c.get(k, ""))
    for a in rep.get("actions", []):
        for k in ("productRaw", "product", "meta", "what", "basis", "how"):
            a[k] = strip_internal_cost(a.get(k, ""))
    rep["check"] = strip_internal_cost(rep.get("check", ""))
    rep["raw"] = strip_internal_cost(rep.get("raw", ""))
    return rep


# 두 AI 리포트의 섹션 제목은 형식이 바뀌어도 같은 일을 가리킨다.
#   기존(제미나이·구 뮤즈): 1) 시장·경쟁 핵심 / 2) 바로 적용할 실행 / 3) 이번 주 체크
#   새 형식(뮤즈 2026-12-21~): ① 시장 핵심 / ② 이번 주 체크 / ③ 바로 실행할 액션
SECTION_RULES = [
    ("check", ("체크",)),
    ("actions", ("실행", "액션")),
    ("core", ("시장", "핵심", "경쟁")),
]
HEADING_RE = re.compile(r"^\s*(?:([1-4])\)|([①-④]))\s*(.*)$")


def classify_heading(label: str) -> str | None:
    for key, words in SECTION_RULES:
        if any(w in label for w in words):
            return key
    return None


def split_sections(text: str) -> dict[str, str]:
    """`1) …` / `① …` 뒤 번호가 달라도 제목 의미로 본문을 나눈다."""
    sections: dict[str, list[str]] = {}
    cur = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        m = HEADING_RE.match(line)
        if m:
            label = m.group(3).strip()
            key = classify_heading(label)
            if key:
                cur = key
                # 제목 줄 끝에 붙은 `[상품명 · 가격 / 리뷰 N]` 은 첫 실행 항목으로 이어 붙인다.
                br = re.search(r"(\[[^\[\]]+\].*)$", label)
                sections[cur] = [br.group(1).strip()] if br else []
                continue
        if cur is not None:
            sections[cur].append(raw_line.rstrip())
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def parse_core_source_tail(line: str) -> dict | None:
    """새 형식: `본문 (출처: [출처명, 날짜, 비고](url); 계산 메모)` 를 나눈다."""
    m = re.match(r"^(.*?)\s*\((출처\s*[:：]\s*.*)\)\s*\.?\s*$", line)
    if not m:
        return None
    text = m.group(1).strip()
    inner = re.sub(r"^출처\s*[:：]\s*", "", m.group(2)).strip()
    item = {"text": text, "source": "", "url": "", "date": "", "figure": ""}

    link = re.search(r"\[([^\]]+)\]\(([^)]+)\)", inner)
    if link:
        label = link.group(1).strip()
        item["url"] = link.group(2).strip()
        before = inner[: link.start()].strip(" ;·,")
        after = inner[link.end() :].strip(" ;·,")
        parts = [p.strip() for p in label.split(",") if p.strip()]
        item["source"] = parts[0] if parts else ""
        if len(parts) > 1 and re.match(r"^\d{4}[.\-/]\d", parts[1]):
            item["date"] = parts[1]
            rest = parts[2:]
        else:
            rest = parts[1:]
        extras = [", ".join(rest) if rest else "", after, before]
        item["figure"] = " · ".join(x for x in extras if x)
        return item

    # 링크 문법([이름](url)) 없이 출처 문장 안에 URL만 적힌 경우(뮤즈 2026-12-28 형식):
    #   `클래스허브, 2026-12-06 발행·공식 도움말 확인, https://...` → url을 꺼내고 나머지를 출처로 둔다.
    plain_url = re.search(r"https?://[^\s)\]\"']+", inner)
    if plain_url:
        item["url"] = plain_url.group(0).rstrip(".,;")
        inner = inner[: plain_url.start()].strip(" ,;·")

    # 링크 없는 출처 표기: `출처: 2026-12-18 수신 메일 및 처리 기록` · `출처: 한성 제공값`
    dm = re.match(r"^(\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})\s+(.+)$", inner)
    if dm:
        item["date"] = dm.group(1)
        item["source"] = dm.group(2).strip()
    else:
        item["source"] = inner
    return item


def parse_core(block: str) -> list[dict]:
    """시장·경쟁 핵심 줄을 text / 출처 / 날짜 / 수치 로 나눈다."""
    items: list[dict] = []
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^[-*•]\s*", "", line).strip()
        if not line:
            continue

        item = {"text": line, "source": "", "url": "", "date": "", "figure": ""}

        # 새 뮤즈 형식: 본문 (출처: [출처명, 날짜, …](url); 메모)
        tail = parse_core_source_tail(line)
        if tail:
            items.append(tail)
            continue

        # 제미나이: 본문 ([출처명](url), 날짜, 수치)
        m = re.match(r"^(.*?)\s*\(\[([^\]]+)\]\(([^)]+)\)\s*,\s*([^,]+)\s*,\s*(.+?)\)\s*\.?$", line)
        if m:
            item.update(
                text=m.group(1).strip(),
                source=m.group(2).strip(),
                url=m.group(3).strip(),
                date=m.group(4).strip(),
                figure=m.group(5).strip(),
            )
            items.append(item)
            continue

        # 뮤즈 등: 본문 (출처명, 날짜[ 확인], 수치)
        m = re.match(
            r"^(.*?)\s*\(([^()]+?)\s*,\s*(\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})(?:\s*확인)?\s*,\s*(.+?)\)\s*\.?$",
            line,
        )
        if m:
            item.update(
                text=m.group(1).strip(),
                source=m.group(2).strip(),
                date=m.group(3).strip(),
                figure=m.group(4).strip(),
            )
            items.append(item)
            continue

        # 출처 정보가 괄호로만 붙은 경우: 본문 (출처, 날짜)
        m = re.match(
            r"^(.*?)\s*\(([^()]+?)\s*,\s*(\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})(?:\s*확인)?\s*\)\s*\.?$",
            line,
        )
        if m:
            item.update(text=m.group(1).strip(), source=m.group(2).strip(), date=m.group(3).strip())
            items.append(item)
            continue

        items.append(item)
    return items


def clean_product(product_text: str) -> tuple[str, str, str]:
    """`미니 자석상장 · 3,000원 / 리뷰 63` → (원래 이름, 가격·리뷰 메타, 묶음 이름)."""
    parts = [p.strip() for p in re.split(r"\s+·\s+|\s*·\s*(?=\d[\d,]*\s*원)", product_text, maxsplit=1)]
    if len(parts) == 1 and "·" in product_text:
        parts = [p.strip() for p in product_text.split("·", 1)]
    name = parts[0].strip()
    meta = parts[1].strip() if len(parts) > 1 else ""
    canon = name
    for keys, target in PRODUCT_RULES:
        if any(k in name for k in keys):
            canon = target
            break
    return name, meta, canon


def parse_actions_gemini(block: str) -> list[dict]:
    """제미나이 형식: [상품 · 가격 / 리뷰 N] 아래 - 무엇 / - 이번 주 근거 / - 실행."""
    actions: list[dict] = []
    matches = list(re.finditer(r"\[([^\[\]]+)\]", block))
    for i, m in enumerate(matches):
        product_text = m.group(1).strip()
        if not product_text or "상품관리" in product_text:
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(block)
        chunk = block[start:end]

        def grab(label_pattern: str) -> str:
            mm = re.search(
                label_pattern + r"\s*[:：]\s*(.+?)(?=\n\s*[-*]\s*(?:무엇|이번 주 근거|근거|실행)\s*[:：]|\Z)",
                chunk,
                re.S,
            )
            return re.sub(r"\s+", " ", mm.group(1)).strip() if mm else ""

        what = grab(r"(?:^|\n)\s*[-*]\s*무엇")
        basis = grab(r"(?:^|\n)\s*[-*]\s*(?:이번 주\s*)?근거")
        how = grab(r"(?:^|\n)\s*[-*]\s*실행")
        if not (what or basis or how):
            continue
        name, meta, canon = clean_product(product_text)
        actions.append(
            {
                "productRaw": name,
                "product": canon,
                "meta": meta,
                "what": what,
                "basis": basis,
                "how": how,
            }
        )
    return actions


def parse_actions_muse(block: str) -> list[dict]:
    """뮤즈 형식: - [상품] 무엇: … / 근거: … / 실행: …"""
    actions: list[dict] = []
    cur = None
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = re.match(r"^[-*]\s*\[([^\]]+)\]\s*(.*)$", line)
        if m:
            if cur:
                actions.append(cur)
            product_text = m.group(1).strip()
            name, meta, canon = clean_product(product_text)
            cur = {
                "productRaw": name,
                "product": canon,
                "meta": meta,
                "what": "",
                "basis": "",
                "how": "",
            }
            rest = m.group(2).strip()
            mm = re.match(r"^무엇\s*[:：]\s*(.*)$", rest)
            if mm:
                cur["what"] = mm.group(1).strip()
            elif rest:
                cur["what"] = rest
            continue
        if cur is None:
            continue
        mm = re.match(r"^(무엇|이번 주 근거|근거|실행)\s*[:：]\s*(.*)$", line)
        if mm:
            key = mm.group(1)
            val = mm.group(2).strip()
            if key == "무엇":
                cur["what"] = val
            elif "근거" in key:
                cur["basis"] = val
            elif key == "실행":
                cur["how"] = val
            continue
        # 줄바꿈으로 이어진 같은 항목 보완
        if cur["how"]:
            cur["how"] = (cur["how"] + " " + line).strip()
        elif cur["basis"]:
            cur["basis"] = (cur["basis"] + " " + line).strip()
        elif cur["what"]:
            cur["what"] = (cur["what"] + " " + line).strip()
    if cur:
        actions.append(cur)
    return [a for a in actions if a["what"] or a["basis"] or a["how"]]


def parse_actions_plain(block: str) -> list[dict]:
    """새 뮤즈 형식: `③ 바로 실행할 액션` 아래 줄별 문장 (상품 괄호 없음).

    문장에 처음 나오는 상품 키워드로 상품명을 묶고, 줄 전체를 실행 문구로 넣는다.
    상품 키워드가 없으면 `공통` 으로 둔다.
    """
    actions: list[dict] = []
    for raw_line in block.splitlines():
        line = re.sub(r"^[-*•]\s*", "", raw_line).strip()
        if not line:
            continue
        # 첫 줄이 제목만 남은 경우는 건너뛴다.
        if not actions and len(line) <= 12 and ("액션" in line or "실행" in line):
            continue
        best = None
        for keys, target in PRODUCT_RULES:
            for k in keys:
                pos = line.find(k)
                if pos >= 0 and (best is None or pos < best[0]):
                    best = (pos, k, target)
        name = best[1] if best else "공통"
        canon = best[2] if best else "공통"
        actions.append(
            {
                "productRaw": name,
                "product": canon,
                "meta": "",
                "what": "",
                "basis": "",
                "how": line,
            }
        )
    return actions


def parse_check(block: str) -> str:
    lines = []
    for i, raw_line in enumerate(block.splitlines()):
        stripped = raw_line.strip()
        if i == 0 and not stripped.startswith(("-", "*", "•")) and "체크" in stripped:
            continue
        line = re.sub(r"^\s*[-*•]\s*", "", raw_line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines).strip()


def parse_report(path: Path, kind: str, meta: dict) -> dict:
    text = clean_text(path.read_text(encoding="utf-8"))
    sections = split_sections(text)

    core_block = sections.get("core", "")
    core_lines = core_block.splitlines()
    # 구 형식에서 제목 줄이 본문에 남아 있으면 첫 줄을 뺀다.
    if core_lines and not core_lines[0].lstrip().startswith(("-", "*", "•")):
        core_block = "\n".join(core_lines[1:])
    core = parse_core(core_block)

    action_block = sections.get("actions", "")
    # 첫 줄의 '바로 적용할 실행' 제목은 제거(제미나이 형식은 제목 뒤에 [상품] 이 붙는다).
    action_lines = action_block.splitlines()
    if action_lines:
        action_lines[0] = re.sub(r"^바로\s*(?:적용할\s*)?(?:실행|액션)\s*", "", action_lines[0]).strip()
        action_block = "\n".join(action_lines)
    has_bracket = action_block.lstrip().startswith("[") or bool(re.search(r"(^|\n)\s*[-*]\s*\[", action_block))
    if has_bracket and kind == "muse":
        actions = parse_actions_muse(action_block) or parse_actions_gemini(action_block)
    elif has_bracket:
        actions = parse_actions_gemini(action_block) or parse_actions_muse(action_block)
    else:
        actions = parse_actions_muse(action_block) or parse_actions_gemini(action_block) or parse_actions_plain(action_block)

    check = parse_check(sections.get("check", ""))

    if not core:
        raise ValueError(f"{path.name}: '시장·경쟁 핵심'을 찾지 못했습니다.")
    if not actions:
        raise ValueError(f"{path.name}: '바로 적용할 실행'을 찾지 못했습니다.")

    rep = {
        "kind": kind,
        "fileName": path.name,
        "fileId": meta.get("fileId", ""),
        "docUrl": meta.get("docUrl", ""),
        "savedAt": meta.get("savedAt", ""),
        "core": core,
        "actions": actions,
        "check": check,
        "raw": text,
    }
    return strip_cost_report(rep)


def main() -> int:
    if not REPORTS_DIR.is_dir():
        print("reports/ 폴더가 없습니다.", file=sys.stderr)
        return 1
    sources = {}
    if SOURCES_FILE.exists():
        try:
            sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"reports/sources.json 형식 오류: {e}", file=sys.stderr)
            return 1

    by_date: dict[str, list[dict]] = {}
    for path in sorted(REPORTS_DIR.glob("*.md")):
        matched = None
        for kind, label, suffix in SOURCE_KINDS:
            if path.name.endswith(suffix):
                m = re.match(r"^(\d{4}-\d{2}-\d{2})_", path.name)
                if not m:
                    continue
                matched = (m.group(1), kind, label)
                break
        if not matched:
            continue
        date, kind, label = matched
        meta = sources.get(path.name, {})
        try:
            rep = parse_report(path, kind, meta)
        except ValueError as e:
            print(f"파싱 실패: {e}", file=sys.stderr)
            return 1
        rep["key"] = kind
        rep["name"] = label
        by_date.setdefault(date, []).append(rep)

    if not by_date:
        print("reports/ 에서 리포트 파일을 찾지 못했습니다.", file=sys.stderr)
        return 1

    order = {"gemini": 0, "muse": 1}
    dates_out = []
    for date in sorted(by_date, reverse=True):
        reps = sorted(by_date[date], key=lambda r: order.get(r["key"], 9))
        for r in reps:
            r.pop("kind", None)
        try:
            day = datetime.strptime(date, "%Y-%m-%d")
            weekday = WEEKDAYS[day.weekday()]
        except ValueError:
            weekday = ""
        dates_out.append({"date": date, "weekday": weekday, "sources": reps})

    now = datetime.now(KST).replace(microsecond=0).isoformat()
    out = {
        "updatedAt": now,
        "sourceFolder": "20 AI 에이전트 > 02 리포트·리서치 (15FCi6YTwheZYTuQASf8ziLlezopkWZUc)",
        "schedule": "제미나이 월·수·금 07:00 · 뮤즈 매일 07:00 저장 → 월·수·금 09:00 아침 정기 묶음",
        "dates": dates_out,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 날짜별 백업 JSON — 대시보드의 '다른 날짜 인사이트 선택'이 정적으로 읽는 파일.
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for d in dates_out:
        archive = {
            "date": d["date"],
            "weekday": d["weekday"],
            "updatedAt": out["updatedAt"],
            "sources": d["sources"],
        }
        (ARCHIVE_DIR / f"{d['date']}.json").write_text(
            json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    n_dates = len(dates_out)
    n_src = sum(len(d["sources"]) for d in dates_out)
    n_core = sum(len(s["core"]) for d in dates_out for s in d["sources"])
    n_act = sum(len(s["actions"]) for d in dates_out for s in d["sources"])
    print(f"저장: {OUT_FILE.relative_to(ROOT)} · 날짜 {n_dates}일 · 리포트 {n_src}건 · 핵심 {n_core}줄 · 실행 {n_act}건")
    print(f"날짜별 백업: {ARCHIVE_DIR.relative_to(ROOT)}/YYYY-MM-DD.json · {n_dates}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
