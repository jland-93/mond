"""
AI 프롬프트 redaction 계약 테스트

`docs/SETUP.md` 8-3 의 계약 R1, R2, R3 을 고정 시드로 만든 입력 전체에서 확인한다.
실패하면 코드를 고치거나 사례를 보고한다. 계약이나 생성 범위를 좁혀서 통과시키지 않는다.
"""

import random
import re
import string

from app.ai.redaction import redact_prompt

RUNS = 20000
ALNUM = string.ascii_letters + string.digits
PLACEHOLDER = re.compile(r"\[REDACTED_[A-Z_]+\]")

BEFORE = [" ", "\n", "key=", "token: ", '"', "'", "(", "값은 ", "AWS_SECRET_ACCESS_KEY=", ": ", "키는"]
AFTER = [" ", "\n", '"', "'", ")", ".", ",", ";", " 입니다", "입니다", "으로 보내줘", "는"]
PLAIN_WORDS = ["scan", "nginx", "asset", "for", "CVEs", "in", "last", "7", "days", "취약점", "요약해줘", "rule", "fired", "v1.2.3"]


def _pick(rng: random.Random, chars: str, n: int) -> str:
    return "".join(rng.choice(chars) for _ in range(n))


def _luhn_number(rng: random.Random) -> str:
    digits = [rng.randrange(10) for _ in range(15)]
    for check in range(10):
        total = 0
        for i, d in enumerate([*digits, check]):
            if i % 2 == 0:
                d = d * 2 - 9 if d * 2 > 9 else d * 2
            total += d
        if total % 10 == 0:
            return "".join(map(str, [*digits, check]))
    raise AssertionError("unreachable")


def _card(rng: random.Random) -> str:
    number = _luhn_number(rng)
    return rng.choice(["", " ", "-"]).join(number[i : i + 4] for i in range(0, 16, 4))


SECRETS = {
    "email": lambda r: _pick(r, string.ascii_lowercase, 5) + "@" + r.choice(["example.com", "corp.co.kr"]),
    "phone": lambda r: "010" + r.choice(["-", " ", ""]) + f"{r.randrange(10000):04d}" + r.choice(["-", " ", ""]) + f"{r.randrange(10000):04d}",
    "rrn": lambda r: f"{r.randrange(100):02d}{r.randrange(1, 13):02d}{r.randrange(1, 29):02d}" + r.choice(["-", ""]) + f"{r.randrange(1, 5)}{r.randrange(10**6):06d}",
    "aws_akid": lambda r: r.choice(["AKIA", "ASIA"]) + _pick(r, string.ascii_uppercase + string.digits, 16),
    "aws_secret": lambda r: _pick(r, ALNUM + "/+", 40),
    "github_token": lambda r: r.choice(["ghp", "gho", "ghs"]) + "_" + _pick(r, ALNUM, 36),
    "api_token": lambda r: "sk-" + _pick(r, ALNUM, 1) + _pick(r, ALNUM + "-_", 28) + _pick(r, ALNUM, 1),
    "jwt": lambda r: "eyJ" + ".".join(_pick(r, ALNUM, 1) + _pick(r, ALNUM + "-_", r.randrange(8, 28)) + _pick(r, ALNUM, 1) for _ in range(3)),
    "cc": _card,
}


def test_r1_a_secret_never_reaches_the_prompt():
    for seed in range(RUNS):
        rng = random.Random(seed)
        kind = rng.choice(sorted(SECRETS))
        secret = SECRETS[kind](rng)
        before, after = rng.choice(BEFORE), rng.choice(AFTER)
        result = redact_prompt(f"please check{before}{secret}{after} in the log")
        where = f"seed {seed}, {kind}: {before!r} {secret!r} {after!r} -> {result.text!r}"
        assert PLACEHOLDER.fullmatch(result.text.removeprefix(f"please check{before}").removesuffix(f"{after} in the log")), where
        assert result.total == 1, where


def test_r2_text_without_secrets_is_unchanged():
    for seed in range(RUNS):
        rng = random.Random(seed)
        text = " ".join(rng.choice(PLAIN_WORDS) for _ in range(rng.randrange(1, 12)))
        result = redact_prompt(text)
        assert result.text == text, f"seed {seed}"
        assert result.counts == {}, f"seed {seed}"


def test_r3_redacting_twice_changes_nothing():
    for seed in range(RUNS):
        rng = random.Random(seed)
        parts = [rng.choice(PLAIN_WORDS + [SECRETS[k](rng) for k in sorted(SECRETS)]) for _ in range(rng.randrange(1, 8))]
        once = redact_prompt(" ".join(parts))
        twice = redact_prompt(once.text)
        assert twice.text == once.text, f"seed {seed}: {once.text!r}"
        assert twice.counts == {}, f"seed {seed}: {once.text!r}"
