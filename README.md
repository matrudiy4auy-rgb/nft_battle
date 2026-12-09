# NFT Battle Bot

Kanalda **NFT battle**, **Ovoz battle**, **Ovoz Jang** va **Random konkurs** o'tkazuvchi Telegram bot (aiogram 3)
+ admin panel + **Mini App** (Web App) + Render'ga tayyor.

## Nimalar bor

**Foydalanuvchi uchun:** NFT battle · Ovoz battle · Ovoz Jang · Random konkurs yaratish; Mening kanalim;
Top reyting; referal havola; ball qo'shish/ayirish (`+5`, `-3`); battleni tugatish; tekshirish (post forward qilib).

**Admin panel** (`/admin`):

| Bo'lim | Nima qiladi |
|---|---|
| Statistika | foydalanuvchilar (bugun / 7 kun), bloklanganlar, kanallar, zayafkalar, battlelar, ovozlar, 7 kunlik grafik |
| Foydalanuvchilar | to'liq ro'yxat (sahifalab), qidirish (ID/@username), ban/unban |
| Majburiy obuna | **oddiy kanal** va **zayafka kanal** qo'shish/olib tashlash |
| Adminlar | + qo'shish / − olib tashlash |
| Premium emojilar | har slotga premium ID qo'shish (+) / o'chirish (−); ID bo'lmasa oddiy emoji |
| Battlelar | tugatish, ball +/−, o'chirish |
| Xabar yuborish | hamma foydalanuvchilarga |
| Sozlamalar | start matni, premium emoji yoq/o'ch, texnik rejim |
| **Web App** | yuqoridagilarning hammasi telefon uchun qulay oynada |

**Zayafka kanal** — kanalda «Yangi a'zolarni tasdiqlash» yoqilgan. Bot maxsus taklif havolasi yaratadi
(`creates_join_request`). Foydalanuvchi shu havola orqali **so'rov yuborsa** majburiy obunadan o'tgan hisoblanadi.
Har bir zayafka kanal uchun: **avto-qabul** (yoq/o'ch) va **«Hammasini qabul qilish»**.
Botga kanalda «Foydalanuvchilarni taklif qilish» huquqi kerak.

## Kompyuterda (VS Code)
```bash
pip install -r requirements.txt
cp .env.example .env     # BOT_TOKEN va ADMINS ni yozing
python main.py           # SQLite + polling
```
Mini App ni kompyuterda sinash uchun https kerak: `ngrok http 8080` qiling va `.env` ga
`BASE_URL=https://....ngrok-free.app` yozing.

## Render (bepul) ga joylash

Render bepul tarifida: fayl tizimi **vaqtincha** (SQLite yo'qoladi) va servis 15 daqiqa so'rov bo'lmasa **uxlaydi**
(qayta uyg'onishi ~1 daqiqa). Shuning uchun bot **webhook** rejimida ishlaydi va baza **tashqi Postgres**da turadi.

1. **Baza.** [neon.tech](https://neon.tech) yoki [supabase.com](https://supabase.com) da bepul Postgres oching va ulanish
   manzilini (`postgresql://...`) nusxalang. (Render'ning o'z bepul Postgres'i ~30 kundan keyin o'chadi.)
2. **GitHub.** Shu papkani GitHub repoga yuklang.
3. **Render.** New → **Blueprint** (yoki Web Service) → reponi tanlang. `render.yaml` hamma sozlamani o'zi qo'yadi.
   Environment'ga yozing: `BOT_TOKEN`, `ADMINS`, `DATABASE_URL`.
4. Deploy tugagach botga `/start`, keyin `/admin` → **Web App** tugmasi chiqadi.
5. **Uxlab qolmasligi uchun:** [uptimerobot.com](https://uptimerobot.com) da bepul monitor oching:
   `https://SIZNING-SERVIS.onrender.com/health`, har 5 daqiqada. (Vaqti tugagan battlelarni avto-yakunlash ham
   servis uyg'oq bo'lganda ishlaydi.)

Eslatma: webhook rejimida foydalanuvchi qaysidir qadamning o'rtasida turganda servis qayta ishga tushsa,
o'sha qadam boshidan boshlanadi (/start yetarli). Ma'lumotlar bazada saqlanadi, yo'qolmaydi.

## Premium emoji
`/admin` → Premium emojilar (yoki Web App → Boshqa): slotni tanlab premium emojining o'zini yuboring (ID avtomatik
olinadi) yoki ID yozing: `123456789` / `premium emoji:123456789`. ID olib tashlansa oddiy emoji qaytadi.
Telegram qabul qilmasa, bot o'zi oddiy emojiga qaytib qayta yuboradi.
