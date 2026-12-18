# zc battil (@xbattilbot) — Render'ga deploy

## Fayllar
bot.py, games.py, webapp.py (qurilma tasdiqlash serveri), adminpanel.py + admin.html (Web admin panel), settings.py, verify.html, emojis.py, requirements.txt, render.yaml

## Deploy (Render)
1. Papkani GitHub'ga push qiling (yangi repo).
2. Render → New → Blueprint → repo'ni tanlang (render.yaml avtomatik o'qiladi).
   Qo'lda qilsangiz: New → Web Service, Build: `pip install -r requirements.txt`, Start: `python bot.py`.
3. Environment o'zgaruvchilari:
   - BOT_TOKEN   — @BotFather tokeni
   - ADMIN_IDS   — admin ID'lari, vergul bilan (123,456)
   - WEBAPP_URL  — https://<servis-nomi>.onrender.com  (qurilma tasdiqlash va admin panel uchun)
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

## Web admin panel (/admin → «🖥 Web panelni ochish»)
Faqat adminlar uchun (Telegram imzosi + admin ro'yxati tekshiriladi). WEBAPP_URL sozlangan bo'lishi shart.
- 📊 Statistika: foydalanuvchilar, battle/konkurs, kanallar, 7 kunlik o'sish grafigi.
- 🛡 Adminlar: ID bo'yicha qo'shish/o'chirish (bazada saqlanadi; ADMIN_IDS dagilar asosiy admin, o'chirib bo'lmaydi).
- ✨ Premium emoji: 38 ta joy uchun ID kiritish (Telegram orqali tekshiriladi). «Tartib bilan joylash»: botga premium emojilarni
  ro'yxat tartibida yuborasiz → bot ID ro'yxatini qaytaradi → panelga tashlaysiz. Saqlagach «Qo'llash» botni qayta ishga tushiradi.
- 🎟 Promokodlar (ishlatilgan/limit, qo'shish, o'chirish), 🛍 Ball do'koni, 🔒 Majburiy kanallar, ⚔️ Battlelar va 🏆 Konkurslar (tugatish) — «Boshqa» bo'limida.
- Bot admin menyusida ham: «🎫 Promokodlar ro'yxati» va «🛍 Mahsulotlar ro'yxati» (o'chirish tugmalari bilan).
- Premium emoji: hamma tugma uchun joy bor (67 ta). ID kiritilmasa oddiy emoji ko'rinadi.

## 📱 Qurilma tasdiqlash — HAR SAFAR so'raladi
Battle'da har bir ovoz berishdan oldin (va «captcha» yoqilgan konkursga har qatnashishdan oldin) foydalanuvchiga **«Qurilmani tasdiqlash»** tugmasi chiqadi.
- Har urinishda yangi **bir martalik kod** beriladi (15 daqiqa amal qiladi). Sahifa shu kodni qaytarsagina ovoz/qatnashish qabul qilinadi — oldin tasdiqlangan bo'lsa ham qayta so'raladi.
- Eskirgan yoki ishlatilgan kod rad etiladi (410), Telegram imzosi 15 daqiqadan eski bo'lsa ham rad etiladi.
- Bir qurilmadan 3 ta akkaunt ovoz bermoqchi bo'lsa → hammasi kanaldan 1 soatga ban, ovozlari o'chadi. Ban tugagach yana urinishsa → battledan chetlatiladi va kanalda battle postiga reply bilan e'lon qilinadi.
- Battle egasiga (bot admini bo'lmasa ham) va adminlarga hisobot: battle havolasi, shu odam va barcha akkauntlari.
- Admin panel → Boshqa → **Qurilmalar**: bir qurilmadan kirgan akkauntlar guruhlari.
- WEBAPP_URL (yoki Render URL) bo'lishi shart: tasdiqlash sahifasi shunga bog'liq.

## 🆕 Foydalanuvchi bot menyusi (Web App olib tashlandi, hammasi botning o'zida)
- 🎁 **Kunlik bonus + 🔥 seriya**: ketma-ket kunlar uchun qo'shimcha ball (har kuni +`streak_step`, 6 kungacha), har 7-kunda katta sovg'a (`streak_week`). Kun o'tkazib yuborilsa seriya 1 dan boshlanadi.
- 🎰 **Omad o'yini**: kuniga 1 marta Telegram slot-mashinasi. 777 = JACKPOT, 3 ta bir xil = katta ball, qolgani = oddiy ball. Barcha miqdorlar admin panelda.
- 🏅 **Reyting**: TOP-10 va sizning o'rningiz.
- 💎 **Darajalar**: 🥚 Yangi → 🥉 Bronza → 🥈 Kumush → 🥇 Oltin → 💎 Olmos → 👑 Afsona (ball bo'yicha), profilda progress chizig'i bilan.
- 📖 **Qo'llanma** endi haqiqiy matn bilan ishlaydi.
- Eski Web App menyu tugmasi bot ishga tushganda o'zi olib tashlanadi.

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

## ⚙️ Admin panel: yangi bo'limlar (Boshqa → Sozlamalar)
- **Tugmalar va tizim** — har bir tugmani yoqish/o'chirish (iOS uslubidagi tugma). O'chirilgan tugma botdagi klaviaturadan yo'qoladi va bosib bo'lmaydi.
  Kanaldagi `#battil` buyrug'iga ta'sir qilmaydi. Shu yerda: «Do'st taklif qilganda ball berish» va **🛠 Texnik rejim** (yoqilsa adminlardan boshqa hamma uchun bot to'xtaydi).
- **Ball sozlamalari** — kunlik bonus (eng kam/eng ko'p), seriya bonuslari, omad o'yini mukofotlari (oddiy/3 ta bir xil/JACKPOT), do'st taklif bonusi, viktorina mukofoti. Darhol kuchga kiradi.
- **Viktorina savollari** — qo'shish (`Savol`, `a | b | c | d`, to'g'ri raqam) va chapga surib o'chirish.
- **Xush kelibsiz matni** — /start dagi matnni o'zgartirish (HTML). Saqlashdan oldin sizga sinov sifatida yuboriladi; bo'sh saqlasangiz standart matn qaytadi.
- **Foydalanuvchilar CSV** — barcha foydalanuvchilar ro'yxati fayl sifatida botga yuboriladi (Excel'da ochiladi).
- /admin ishonchliroq: Web panel tugmasi birinchi yuboriladi; premium emoji ID'si xato bo'lsa ham oddiy tugma/klaviatura bilan ishlaydi. Panelning bir bo'limi yuklanmasa ham qolganlari ishlaydi.

## 🎨 Yangi admin panel dizayni
Aurora fon, shisha kartalar, gradient tab bar, jonli statistika (bugungi bonus, omad o'yini, seriyadagilar, tasdiqlangan qurilmalar), yorug/qorong'i mavzu. Barcha eski imkoniyatlar saqlangan.

## 🏷 Bot nomi
Standart nom: **zc battil**. Admin panel → Boshqa → Sozlamalar → **Bot nomi** orqali o'zgartiriladi (Telegram'dagi nom, tavsif va xush kelibsiz matni birdan yangilanadi).
