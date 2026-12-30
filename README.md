# کنتور هوشمند (پروژه کارشناسی)

## اجرا
```bash
python -m venv .venv
source .venv/bin/activate          # ویندوز: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py demo              # ساخت مدیر و مشترک نمونه؛ گذرواژه‌ها چاپ می‌شوند
uvicorn app.main:app               # http://127.0.0.1:8000
```
فقط یک پردازه اجرا کنید (بدون `--workers`)؛ پایش زنده در حافظه نگهداری می‌شود.

## کنتور شبیه‌سازی‌شده
از دکمه‌ی صفحه‌ی «پایش زنده»، یا در ترمینال دوم:
```bash
python manage.py key 1000000010026          # کلید کنتور
python simulator.py 1000000010026 <کلید>
```

## بررسی
```bash
python -m pytest -q
python evaluate.py                 # اعداد پایان‌نامه
```

## ساختار
`app/`: config، billid، data، ai، analytics، auth، billing، live، db، main
`static/`: رابط کاربری، درگاه آزمایشی، Chart.js (مجوز MIT) و فونت وزیرمتن (SIL OFL)

## محدودیت‌ها
داده مصنوعی است؛ تعرفه‌ها ساده و تأییدنشده‌اند؛ درگاه پرداخت و خاموشی آزمایشی‌اند.
برای استقرار واقعی: HTTPS (و `SMARTMETER_HTTPS=1`)، تأیید پیامکی، بازیابی گذرواژه.
