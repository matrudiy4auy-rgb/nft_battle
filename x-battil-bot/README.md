# X battil (@xbattilbot) — Render'ga deploy

## Fayllar
bot.py, games.py, webapp.py, userapp.py, settings.py, app.html, verify.html, emojis.py, requirements.txt, render.yaml, .python-version

## Deploy (Render)
1. Papkani GitHub'ga push qiling (yangi repo).
2. Render → New → Blueprint → repo'ni tanlang (render.yaml avtomatik o'qiladi).
   Qo'lda qilsangiz: New → Web Service, Build: `pip install -r requirements.txt`, Start: `python bot.py`.
3. Environment o'zgaruvchilari:
   - BOT_TOKEN   — @BotFather tokeni
   - ADMIN_IDS   — admin ID'lari, vergul bilan (123,456)
   - WEBAPP_URL  — https://<servis-nomi>.onrender.com  (qurilma tekshiruvi uchun)
   - DB_PATH     — /data/bot.db  (Persistent Disk, mount: /data)
   - EMOJI_IDS   — ixtiyoriy, premium emoji ID'lari JSON: {"battle":"123..."}
4. Faqat BITTA instance ishlating (polling).

## Muhim
- Persistent Disk faqat pullik rejada (Starter). Bepul rejada bot.db har restartda o'chadi
  va servis 15 daqiqadan keyin uxlaydi.
- Disk ulamasangiz ma'lumotlar yo'qoladi.

## Kanal buyruqlari (bot kanalda admin bo'lishi kerak)
- `#battil` — shu kanalga battle posti chiqadi (tugash vaqti yo'q, qo'lda tugatiladi).
- `#tuga` — shu kanaldagi faol battle tugatiladi, natijalar e'lon qilinadi.
- `#kick 123456789` — foydalanuvchi shu kanaldan 1 soatga ban qilinadi (`#kick 123456789 3` = 3 soat). Ovozlari avtomatik olib tashlanadi.
  Guruhda admin odamning xabariga `#kick` deb javob bersa ham ishlaydi. Adminlar ban qilinmaydi.

## Admin panel (/admin)
- 🔒 Majburiy kanallar — botdan foydalanish uchun obuna shart bo'lgan kanallar (bot kanalda admin, kanal ochiq bo'lishi kerak).
  Adminlar bundan ozod. Obunasiz foydalanuvchiga kanal tugmalari va «Tekshirish» chiqadi; deep-link (ovoz/qatnashish) obunadan keyin davom etadi.
- 📢 Xabar yuborish — kimga: foydalanuvchilarga / ulangan kanallarga / ikkalasiga. Yuborishdan oldin tasdiqlash so'raladi.
- 📋 Ulangan kanallar — battle/konkurs yaratilgan kanallar ro'yxati.

## Web App admin panel (/admin → «🖥 Web panelni ochish»)
Faqat adminlar uchun (Telegram imzosi + admin ro'yxati tekshiriladi). WEBAPP_URL sozlangan bo'lishi shart.
- 📊 Statistika: foydalanuvchilar, battle/konkurs, kanallar, 7 kunlik o'sish grafigi.
- 🛡 Adminlar: ID bo'yicha qo'shish/o'chirish (bazada saqlanadi; ADMIN_IDS dagilar asosiy admin, o'chirib bo'lmaydi).
- ✨ Premium emoji: 38 ta joy uchun ID kiritish (Telegram orqali tekshiriladi). «Tartib bilan joylash»: botga premium emojilarni
  ro'yxat tartibida yuborasiz → bot ID ro'yxatini qaytaradi → panelga tashlaysiz. Saqlagach «Qo'llash» botni qayta ishga tushiradi.
- 🎟 Promokodlar (ishlatilgan/limit, qo'shish, o'chirish), 🛍 Ball do'koni, 🔒 Majburiy kanallar, ⚔️ Battlelar va 🏆 Konkurslar (tugatish) — «Boshqa» bo'limida.
- Bot admin menyusida ham: «🎫 Promokodlar ro'yxati» va «🛍 Mahsulotlar ro'yxati» (o'chirish tugmalari bilan).
- Premium emoji: hamma tugma uchun joy bor (67 ta). ID kiritilmasa oddiy emoji ko'rinadi.

## Multi-akkaunt himoyasi (battle)
Bir qurilmadan (qurilma tasdiqlash orqali aniqlanadi) 3 ta akkaunt ovoz bermoqchi bo'lsa → hammasi kanaldan 1 soatga ban, ovozlari o'chadi.
Ban tugagach yana urinishsa → battledan chetlatiladi, ovozlari o'chadi va kanalda battle postiga reply bilan e'lon qilinadi.
WEBAPP_URL (yoki Render URL) bo'lishi shart: qurilma tekshiruvi shunga bog'liq.

## Kanal postlarida premium emoji
Telegram qoidasi: kanallarda faqat Fragment'da qo'shimcha username sotib olgan botlar premium emoji ishlata oladi.
Shuning uchun kanal postlari va ularning tugmalari oddiy emoji bilan chiqadi. Botda Fragment username bo'lsa, Render'da CHANNEL_PREMIUM=1 qo'ying.

## Majburiy kanallar: turlari
- **Oddiy kanal** — ochiq (@username) yoki yopiq (ID: -100…) bo'lishi mumkin; yopiq bo'lsa bot oddiy taklif havolasini o'zi yaratadi.
- **Zayafka kanal** — ariza (join request) bilan kiriladi; ochiq yoki yopiq (ID: -100…) bo'ladi. Bot kanalda admin bo'lishi va «Foydalanuvchilarni taklif qilish» huquqiga ega bo'lishi kerak.
  Ariza yuborgan foydalanuvchi obuna hisoblanadi; arizalarni web paneldan tasdiqlash/rad etish mumkin.
- Web panel → Boshqa → Majburiy kanallar → kanalni bosing: obunachilar, botdan kirganlar, foizlar, zayafkalar, o'chirish.
- «Botdan kirganlar» = bot orqali obuna tekshiruvidan o'tgan foydalanuvchilar (shu funksiya yoqilgandan keyin hisoblanadi).

## Multi-akkaunt hisoboti
Battle egasiga (bot admini bo'lmasa ham) va adminlarga: battle havolasi, shu odam va barcha akkauntlari (@username yoki profil havolasi).
- Botni kanalga admin qilsangiz, bot adminlarga shu kanalning ID sini yuboradi (yopiq kanalni qo'shish uchun kerak).

## Yopiq kanalni qo'shish (havola bor, username yo'q)
Telegram Bot API taklif havolasidan kanalni o'zi aniqlay olmaydi, shuning uchun:
1. Botni kanalga admin qiling (yoki mavjud kanalga biror xabar yozing): bot kanalni eslab qoladi.
2. Web panel → Majburiy kanallar → ➕ → «Bot admin bo'lgan kanallar» ro'yxatidan tanlang (yoki taklif havolasini yopishtiring).

## 🚀 X battil Web App (/app) — YANGI
Foydalanuvchilar uchun to'liq Mini App. Botdagi hamma tugma bu yerda ham bor, har bir tugmada o'zi harakatlanuvchi emoji bor.
Ochilish yo'llari: botdagi «🚀 X battil'ni ochish» tugmasi (/start va /app), shuningdek chatning pastki chap «X battil» menyu tugmasi (bot ishga tushganda o'zi o'rnatiladi).
**Muhim:** WEBAPP_URL sozlangan bo'lishi shart (https://<servis>.onrender.com).
- 🏠 Bosh: Battle/Konkurs yaratish, Mening battlelarim/konkurslarim, Profil, Til, Murojaat, Qo'llanma, Bonus menyu (+ adminlarga «Admin panel»).
- ⚔️ Battle: o'z battle va konkurslaringiz ro'yxati, jonli natijalar (animatsiyali grafik), to'xtatish; battle'ni ID bo'yicha ko'rish.
- 🎁 Bonus: kunlik bonus (konfetti), viktorina, ball do'koni, promokod, do'st taklif qilish havolasi.
- 🏆 Reyting: ball bo'yicha top-20.  👤 Profil: ID, ball, o'rin, til (uz/ru/en).
- Battle yaratish to'g'ridan-to'g'ri Web App ichida (nom, sovrin, vaqt/ovoz bilan tugash, til, qo'shimcha majburiy kanallar, kanal). Konkurs yaratish botda davom etadi (post kerak).
- Majburiy kanallar Web Appda ham ishlaydi (obuna bo'lmagan foydalanuvchiga obuna ekrani chiqadi).
- Animatsiya: har bir emoji CSS bilan o'zi harakatlanadi; bosilganda portlash/konfetti/haptik. Google Noto'ning haqiqiy animatsiyali emojisi mavjud bo'lsa, avtomatik almashtiriladi.
- Bot nomi (X battil), tavsifi va menyu tugmasi ishga tushganda avtomatik o'rnatiladi (BotFather'da username @xbattilbot bo'lsin).

## ⚙️ Admin panel: yangi bo'limlar (Boshqa → Sozlamalar)
- **Tugmalar va tizim** — har bir tugmani yoqish/o'chirish (iOS uslubidagi tugma). O'chirilgan tugma botdagi klaviaturadan ham, Web Appdan ham yo'qoladi va bosib bo'lmaydi.
  Kanaldagi `#battil` buyrug'iga ta'sir qilmaydi. Shu yerda: «Do'st taklif qilganda ball berish» va **🛠 Texnik rejim** (yoqilsa adminlardan boshqa hamma uchun bot va Web App to'xtaydi).
- **Ball sozlamalari** — kunlik bonus (eng kam/eng ko'p), do'st taklif bonusi, viktorina mukofoti. Darhol kuchga kiradi.
- **Viktorina savollari** — qo'shish (`Savol`, `a | b | c | d`, to'g'ri raqam) va chapga surib o'chirish.
- **Xush kelibsiz matni** — /start dagi matnni o'zgartirish (HTML). Saqlashdan oldin sizga sinov sifatida yuboriladi; bo'sh saqlasangiz standart matn qaytadi.
- **Foydalanuvchilar CSV** — barcha foydalanuvchilar ro'yxati fayl sifatida botga yuboriladi (Excel'da ochiladi).
- /admin ishonchliroq: Web panel tugmasi birinchi yuboriladi; premium emoji ID'si xato bo'lsa ham oddiy tugma/klaviatura bilan ishlaydi. Panelning bir bo'limi yuklanmasa ham qolganlari ishlaydi.
