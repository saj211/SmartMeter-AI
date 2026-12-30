"""Iranian bill ID: file code (<=8) + company (3) + service type (1) + check digit (1).

The bill ID identifies the company and the service, NOT the tariff type or climate
region. Those must come from the utility's subscriber registry.
"""
ELECTRICITY = "2"


def check_digit(body: str) -> int:
    total = sum(int(d) * (2 + i % 6) for i, d in enumerate(reversed(body)))
    r = total % 11
    return 0 if r < 2 else 11 - r


def make(file_code: int, company: int) -> str:
    body = f"{file_code:08d}{company:03d}{ELECTRICITY}"
    return body + str(check_digit(body))


def parse(bill_id: str) -> dict:
    digits = bill_id.strip()
    if not (digits.isascii() and digits.isdigit() and 6 <= len(digits) <= 13):
        raise ValueError("شناسه قبض باید ۶ تا ۱۳ رقم باشد")
    digits = digits.zfill(13)
    if check_digit(digits[:-1]) != int(digits[-1]):
        raise ValueError("رقم کنترلی شناسه قبض درست نیست")
    if digits[-2] != ELECTRICITY:
        raise ValueError("این شناسه مربوط به قبض برق نیست")
    return {"bill_id": digits, "file_code": digits[:8], "company": digits[8:11]}
