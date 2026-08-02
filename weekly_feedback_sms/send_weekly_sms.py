"""
주간 피드백 시트를 읽어 결석하지 않은 학생의 어머니께 edu.macgai7.com에서 SMS를 발송하는 자동화 스크립트.

전제:
- 구글 시트는 "링크가 있는 모든 사용자에게 공개" 상태여야 CSV로 읽을 수 있음.
- 시트 구조 (헤더 없이 데이터부터 시작):
    A열: 학생 이름 (예: "김민경:") - 끝의 콜론은 제거하고 사용
    B열: 그대로 전송할 피드백 문구
    C열: 결석여부 (체크박스, TRUE/FALSE) - TRUE면 발송 대상에서 제외
    D열: 결석 사유 (사용 안 함)
    E열: 이름 일치 체크 (사용 안 함)
  "< 클래스명 >" 같은 구분 행은 자동으로 건너뜀.
- edu.macgai7.com 로그인은 브라우저에 아이디/비밀번호가 자동완성되어 있고,
  로그인 버튼만 사용자가 직접 눌러야 하는 상황을 가정. 스크립트는 로그인 완료를
  기다렸다가 이어서 진행한다.
- SELECTOR_* 상수는 실제 send_sms.aspx 페이지 구조를 보고 채워야 하는 자리표시자다.
  이 코드를 작성한 환경에서는 edu.macgai7.com에 네트워크 접근이 차단되어 있어
  실제 DOM을 확인하지 못했다. 로컬에서 브라우저 개발자도구(F12) 또는
  `playwright codegen https://edu.macgai7.com/teacher/mypage/send_sms.aspx`
  로 정확한 값을 채워 넣을 것.
"""

import argparse
import io
import sys

import pandas as pd
import requests
from playwright.sync_api import sync_playwright

SHEET_ID = "1v-hDoYI2zVQgLfsDxxmPHmzhYmW5mbTWWt15gk4okiM"
DEFAULT_GID = "1203497629"

SMS_URL = "https://edu.macgai7.com/teacher/mypage/send_sms.aspx"

# ============================================================================
# TODO: 아래 선택자들을 실제 페이지 구조에 맞게 채워야 합니다.
# 방법: 로컬에서 `playwright codegen <SMS_URL>` 실행 후 검색창 입력, 결과 선택,
#       문자 입력, 전송 버튼 클릭을 재현하면서 나오는 선택자를 그대로 옮겨 적으면 됨.
# ============================================================================
SELECTOR_LOGIN_CHECK = "#TODO_로그인후에만_존재하는_요소"       # 로그인 완료 판별용 요소
SELECTOR_NAME_SEARCH_INPUT = "#TODO_학생이름_검색창"
SELECTOR_SEARCH_BUTTON = "#TODO_검색버튼"
SELECTOR_STUDENT_RESULT_ROW = "#TODO_검색결과_학생행"          # 검색 결과가 여러 명일 때 선택
SELECTOR_MESSAGE_TEXTAREA = "#TODO_문자내용_입력창"
SELECTOR_SEND_BUTTON = "#TODO_전송버튼"
# ============================================================================


def fetch_sheet_rows(sheet_id: str, gid: str) -> pd.DataFrame:
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return pd.read_csv(
        io.StringIO(resp.text),
        header=None,
        names=["name", "message", "absent", "reason", "match_check"],
    )


def extract_targets(df: pd.DataFrame) -> list[tuple[str, str]]:
    """(학생이름, 문자내용) 목록. 구분행/결석/내용없음은 제외."""
    targets = []
    for _, row in df.iterrows():
        raw_name = row["name"]
        if pd.isna(raw_name):
            continue
        name = str(raw_name).strip()
        if not name or name.startswith("<"):
            continue

        absent = str(row["absent"]).strip().upper() == "TRUE"
        if absent:
            continue

        message = row["message"]
        if pd.isna(message) or not str(message).strip():
            continue

        targets.append((name.rstrip(":").strip(), str(message).strip()))
    return targets


def run(targets: list[tuple[str, str]], dry_run: bool, auto_send: bool) -> None:
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir="./.browser_profile",
            headless=False,
        )
        page = context.new_page()
        page.goto(SMS_URL)

        input(
            "\n브라우저에 아이디/비밀번호가 자동완성되어 있다면 로그인 버튼을 직접 눌러주세요.\n"
            "로그인이 완료되면 여기로 돌아와 Enter를 눌러 계속하세요..."
        )

        for name, message in targets:
            print(f"\n[{name}] 처리 중...")
            page.fill(SELECTOR_NAME_SEARCH_INPUT, name)
            page.click(SELECTOR_SEARCH_BUTTON)
            page.wait_for_timeout(1000)
            # TODO: 검색 결과가 여러 명일 경우 SELECTOR_STUDENT_RESULT_ROW로 선택하는 로직 추가
            page.fill(SELECTOR_MESSAGE_TEXTAREA, message)

            if dry_run:
                input(f"  [dry-run] '{name}'에게 보낼 내용 확인만 하고 전송은 하지 않습니다. Enter로 다음...")
                continue

            if not auto_send:
                confirm = input(f"  '{name}' 어머니께 전송하시겠습니까? (y/n): ").strip().lower()
                if confirm != "y":
                    print("  건너뜀")
                    continue

            page.click(SELECTOR_SEND_BUTTON)
            page.wait_for_timeout(1000)
            print(f"  [{name}] 전송 완료")

        context.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="주간 피드백 시트 기반 학부모 SMS 자동 발송")
    parser.add_argument("--gid", default=DEFAULT_GID, help="구글 시트 탭(gid). 주차별 탭이 다르면 변경")
    parser.add_argument("--dry-run", action="store_true", help="필드만 채우고 실제 전송은 하지 않음")
    parser.add_argument("--auto-send", action="store_true", help="건별 확인 없이 자동 전송 (주의해서 사용)")
    args = parser.parse_args()

    df = fetch_sheet_rows(SHEET_ID, args.gid)
    targets = extract_targets(df)

    if not targets:
        print("발송 대상이 없습니다. 시트 내용이나 gid를 확인해주세요.")
        sys.exit(1)

    print(f"총 {len(targets)}명에게 문자를 보낼 준비가 되었습니다:")
    for name, message in targets:
        preview = message if len(message) <= 40 else message[:40] + "..."
        print(f"  - {name}: {preview}")

    run(targets, dry_run=args.dry_run, auto_send=args.auto_send)


if __name__ == "__main__":
    main()
