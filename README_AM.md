# Free Bingo Telegram Bot — V2

ይህ ነፃ የጨዋታ/ልምምድ ስርዓት ነው። ገንዘብ ማስገባት፣ ውርርድ፣ የገንዘብ ሽልማት ወይም ነጥብን ወደ ገንዘብ መቀየር አያካትትም።

## በTermux ላይ መጫን
```bash
pkg update -y
pkg install python unzip -y
pip install -r requirements.txt
```

Telegram BotFather ውስጥ bot ፍጠር። Token-ህን ለማንም አትላክ። በTermux ውስጥ እነዚህን አስገባ፦
```bash
export BOT_TOKEN='YOUR_BOT_TOKEN'
export DASHBOARD_KEY='choose-a-long-private-password'
export PORT=8080
python bot.py
```

Dashboard በስልክህ browser ላይ `http://127.0.0.1:8080` ብለህ ክፈት፤ Dashboard key-ውን አስገባ።

## Bot ትዕዛዞች
- `/start` መመዝገብ
- `/card` ካርድ ማግኘት
- `/status` የጨዋታ ሁኔታ
- `/bingo` የBingo ጥያቄ ማቅረብ፤ backend በቁጥሮች ያረጋግጣል
- `/top` የነጥብ ደረጃ ማየት

## የAdmin Dashboard
Create game → Start → Draw number. ጨዋታውን ለመጨረስ End ተጠቀም። የBingo ማረጋገጫ በተጠሩ ቁጥሮች ላይ የተመሰረተ ረድፍ፣ አምድ ወይም ዲያጎናል ይፈትሻል። የተረጋገጠ አሸናፊ 10 ምናባዊ ነጥብ ያገኛል።

## ጥንቃቄ
ይህ የመነሻ ስሪት ነው። ለህዝብ ከማቅረብ በፊት የደህንነት ግምገማ፣ የተጫዋቾች ጭነት ሙከራ፣ backup እና hosting ያስፈልጋሉ። የDashboard ውስጥ ያለው key በግል አቆይ።
