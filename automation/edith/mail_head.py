"""메일 머리글 — 제목의 띄어쓰기와 수신 거부 주소가 받는 사람에게 그대로 가게 한다(2026-12-27).

발송 서버(GitHub ubuntu-24.04, 파이썬 3.12)는 긴 한글 제목을 여러 조각으로 나눠 적으면서 조각 사이의 빈칸을 잃는다. 12/15 메일은
'카톡은 되고전화는 아직', 12/02 는 '포인트가쌓인다'로 도착했다(나간 제목 183개를 같은 버전으로 다시 만들어 보니 48개가 이랬다).
수신 거부 주소도 같은 자리에서 '=?utf-8?q?…' 로 바뀌어 메일 앱의 '구독 취소'가 읽지 못했다. 새 파이썬은 고쳐졌지만 서버 버전에 기대지 않는다.
보내는 메일은 모두 new_mail() 로 만든다(selftest 가 본다).
"""
from email.header import Header
from email.message import EmailMessage
from email.policy import EmailPolicy


def _line(name, value, sep):
    """우리가 직접 적는 머리글 두 가지 — 그 밖에는 None(파이썬에 맡긴다)."""
    text = str(value)
    if name.lower() == "subject" and not text.isascii():
        return f"{name}: {Header(text, 'utf-8', maxlinelen=75, header_name=name).encode(linesep=sep)}{sep}"
    if name.lower() == "list-unsubscribe":
        return f"{name}: " + f",{sep} ".join(x.strip() for x in text.split(",")) + sep
    return None


class _Policy(EmailPolicy):
    def fold(self, name, value):
        return _line(name, value, self.linesep) or super().fold(name, value)

    def fold_binary(self, name, value):
        line = _line(name, value, self.linesep)
        return line.encode("ascii") if line else super().fold_binary(name, value)


def new_mail():
    return EmailMessage(policy=_Policy())
