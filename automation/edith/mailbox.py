"""받은 메일함(IMAP) 접속 — 서버의 인증서를 확인하고 연결한다(2026-12-29).

파이썬의 IMAP4_SSL 은 따로 시키지 않으면 인증서를 보지 않는다. 이 연결로 Gmail 앱 비밀번호가 오가니 진짜 Gmail 인지 확인한 뒤에만 로그인한다.
메일함을 여는 곳은 모두 open_mailbox() 를 쓴다(selftest 가 본다).
"""
import imaplib
import os
import ssl


def open_mailbox(timeout=60):
    """timeout 초 동안 답이 없으면 멈춘다 — 말 없는 메일함을 붙잡고 작업 전체가 서 있지 않게."""
    return imaplib.IMAP4_SSL(os.environ.get("IMAP_HOST") or "imap.gmail.com", 993, ssl_context=ssl.create_default_context(), timeout=timeout)
