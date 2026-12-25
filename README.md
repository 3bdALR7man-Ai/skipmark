<p align="center"><img src="docs/images/banner.png" alt="SkipMark: زر التخطي يطلع بوقته"></p>

<p align="center"><a href="https://github.com/3bdALR7man-Ai/skipmark/releases/latest/download/SkipMark-Setup.exe"><img src="docs/images/download.png" width="300" alt="نزّل SkipMark لويندوز"></a></p>

<p align="center">
<a href="https://github.com/3bdALR7man-Ai/skipmark/releases/latest"><img src="https://img.shields.io/github/v/release/3bdALR7man-Ai/skipmark?color=efb856&labelColor=1a1420" alt="release"></a>
<a href="https://github.com/3bdALR7man-Ai/skipmark/actions/workflows/build.yml"><img src="https://img.shields.io/github/actions/workflow/status/3bdALR7man-Ai/skipmark/build.yml?branch=main&labelColor=1a1420" alt="build"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/3bdALR7man-Ai/skipmark?color=a45a3f&labelColor=1a1420" alt="license"></a>
</p>

<div dir="rtl">

يكتشف مقدمة الحلقة ونهايتها من الفيديو نفسه، ويعطي Emby وJellyfin علامات التخطي.

- **يشتغل على جهازك:** حلقاتك ما تنرفع لأي مكان.
- **ما يعتمد على اللغة:** يكشف مكان الكتابة وما يقراها، ومضبوط على مسلسلات عربية وأجنبية.
- **يستخدم كرت الشاشة:** وإذا ما لقى كرت مناسب يكمل على المعالج.

![زر تخطي المقدمة في Jellyfin](docs/images/jellyfin-skip-intro.png)

<sub>الصور من مسلسل وهمي اسمه «مدينة الرمال»، مرسوم بالكود للتجربة.</sub>

## التثبيت

![التثبيت بثلاث خطوات](docs/images/install.png)

1. نزّل [ملف التثبيت](https://github.com/3bdALR7man-Ai/skipmark/releases/latest/download/SkipMark-Setup.exe) وشغّله. ينزّل وقتها نموذج كشف الكتابة (97 ميجا) مرة وحدة.
2. اختر وين تنحط علامة النهاية، وأي إضافة تبي.
3. أعد تشغيل Emby أو Jellyfin، وكمّل من القسم اللي يخصك تحت.

المحرك يشتغل مخفي مع الجهاز. عشان تتأكد إنه شغّال، افتح «حالة SkipMark» من قائمة ابدأ.

- **تحذير ويندوز:** الملف غير موقّع، فممكن تطلع لك شاشة SmartScreen. اضغط **More info** وبعدها **Run anyway**.
- **إضافة Jellyfin:** إذا ما طلع لك خيارها، شغّل ملف التثبيت مرة ثانية واختر التثبيت لكل المستخدمين.
- **بدون Emby أو Jellyfin على نفس الجهاز:** تحتاج ffmpeg، لأن المحرك يستخدم النسخة اللي معاهم.
- **التحديث:** شغّل ملف التثبيت الجديد فوق القديم، وبعدها أعد تشغيل Emby أو Jellyfin.
- **الحذف:** من إعدادات ويندوز، مثل أي برنامج. العلامات اللي انكتبت تبقى.

### إذا صار شي غلط

| اللي يطلع لك | الحل |
|---|---|
| `The SkipMark engine does not answer` | المحرك طافي. شغّل **SkipMark** من قائمة ابدأ، وبعدها أعد المهمة |
| `ffmpeg was not found` | ركّب ffmpeg، وشغّل المحرك من جديد |
| ملف التثبيت يقول فيه نسخة ثانية من المحرك | سكّر نافذة النسخة القديمة أو احذفها، واضغط إعادة المحاولة |
| `the first 20 files all failed` | غالبًا المحرك ما يوصل لمجلدات الفيديو. السبب مكتوب بآخر الرسالة |

سجل المحرك في `%LOCALAPPDATA%\skipmark\engine.log`.

## إضافة Emby

1. افتح إعدادات SkipMark من صفحة الإضافات. اكتب اسم مسلسل واحد في **Only this series** للتجربة، وشغّل **Write markers**.
2. من **Scheduled Tasks** شغّل `SkipMark: detect intros and credits`. وتشتغل لحالها كل يوم الساعة 4 الفجر.
3. إذا عجبتك النتيجة، فضّ خانة **Only this series** عشان تشتغل على كل المكتبة.

![زر الحلقة التالية في Emby](docs/images/emby-next-episode.png)

| الخيار | معناه |
|---|---|
| Engine address | عنوان المحرك. خله مثل ما هو إذا Emby والمحرك على نفس الجهاز |
| Write markers | مطفي = تجربة، يكتب النتيجة في السجل بس. شغّله عشان يحفظ العلامات |
| Replace existing markers | مطفي = يعبّي الناقص بس. إذا شغلته يحفظ نسخة من القديم قبل ما يستبدله |
| Only this series | اسم مسلسل واحد للتجربة. فاضي = كل المكتبة |

<details>
<summary>صورة الإعدادات وملاحظات</summary>

![إعدادات Emby](docs/images/emby-settings.png)

- علامة نهاية في النصف الأول من الحلقة (مثل 0:00) يعتبرها غلط ويصلحها.
- النسخة الاحتياطية في `plugins\configurations\SkipMark\replaced-markers.tsv`.
- إذا عندك إضافة ثانية تكتب علامات النهاية، طفّ كشفها التلقائي عشان ما يتعارضون.
- زر Skip Intro يحتاج اشتراك Emby Premiere، وهذا [شرط من Emby نفسه](https://emby.media/support/articles/Intro-Skip.html). زر «الحلقة التالية» طلع لنا على خادم تجربة بدون اشتراك.

</details>

## إضافة Jellyfin

من **Scheduled Tasks** شغّل `Media Segment Scan`، وبس.

<details>
<summary>صورة الإعدادات</summary>

![إعدادات Jellyfin](docs/images/jellyfin-settings.png)

</details>

## شلون يشتغل

![المقدمة](docs/images/how-intro.png)

![النهاية](docs/images/how-credits.png)

## الفرق بينه وبين Plex

عندك وضعين تختار بينهم وقت التثبيت، والفرق وين تنحط علامة النهاية.

### وضع Plex: نفس توقيته بالضبط

قارنّا علامة النهاية مع العلامات اللي خزّنها Plex نفسه، على 102 حلقة من 102 مسلسل ما دخلت في الضبط. **طلعت مطابقة في الـ102 كلها، والفرق صفر ملي ثانية.** المحرك يحسبها من الفيديو، وما يقرا شي من Plex.

![مطابقة Plex](docs/images/plex-same.png)

### وضع «أول ما تخلص القصة» (`--refine`)

علامة Plex غالبًا تطلع بعد ما يبدأ التتر بكم ثانية. هالخيار يقدّمها لنهاية القصة، فنتيجته تختلف عن Plex عن قصد.

![الفرق على نفس الحلقة](docs/images/plex-vs-refine.png)

### هل هو أفضل من Plex؟

في توقيت علامة النهاية، نعم مع `--refine` على العينة اللي فحصناها. أخذنا 30 حلقة عشوائية من الـ102، وراجعنا صور من قبل وبعد كل علامة:

| العلامة | عند Plex | مع `--refine` |
|---|---|---|
| على نهاية القصة (فرق ثانية أو أقل) | 5 | 27 |
| متأخرة | 23 | 2 |
| بدري | 2 | 1 |

![مقارنة 30 حلقة](docs/images/plex-30-episodes.png)

الحلقات اللي تأخر فيها Plex، نصها متأخر 3.2 ثواني أو أكثر، وأقصاها 7.9 ثانية. وبعد الفحص صلحنا الحلقتين المتأخرتين مع `--refine`، والأرقام والرسم فوق من قبل التصليح.

مو أفضل في كل شي:

- **برامج المقابلات:** ممكن تطلع العلامة بدري مع `--refine`.
- **السرعة:** خيار `--refine` أبطأ من الوضع العادي، لأنه يقارن مع الحلقات المجاورة.
- **العينة:** 30 حلقة بس، وكلها حلقات لقى فيها Plex علامة. مسلسلاتك ممكن تعطي نتيجة ثانية.

## التثبيت اليدوي

طريقة ثانية بدون ملف التثبيت. تحتاج [Python](https://www.python.org/downloads/) 3.12 أو أحدث، وffmpeg.

1. نزّل المشروع من **Code → Download ZIP** وفك الضغط.
2. شغّل `setup.cmd` مرة وحدة، وبعدها `start-engine.cmd --refine` وخله مفتوح. بدون `--refine` تطلع العلامة بتوقيت Plex.
3. نزّل ملف الإضافة من [Releases](../../releases). لـ Emby حط `SkipMark.Emby.dll` في `programdata\plugins`، ولـ Jellyfin حط `SkipMark.Jellyfin.dll` في `plugins\SkipMark`، وأعد التشغيل.

## إذا الخادم في Docker

خل عنوان المحرك `http://host.docker.internal:8765`، وعلّم المحرك وين الملفات على جهازك:

</div>

```bat
start-engine.cmd --map "/media=H:/series"
```

<div dir="rtl">

المحرك يسمع على جهازك بس (`127.0.0.1`). جربناه مع Docker Desktop على ويندوز.

## أي ملف أو مجلد

</div>

```bat
venv\Scripts\python.exe engine\skipmark.py "H:\series\Show\Season 01"
venv\Scripts\python.exe engine\skipmark.py "movie.mkv" --json
venv\Scripts\python.exe engine\skipmark.py "H:\series\Show" --edl
```

<div dir="rtl">

خيار `--edl` يكتب ملف `.edl` جنب كل فيديو للمشغلات اللي تدعمه، مثل Kodi، وما يكتب فوق ملف موجود. كتابة الملف مجربة، بس ما جربناه داخل Kodi.

## الدقة

### التتر

وضع Plex يتبع طريقته، و[المقارنة فوق](#الفرق-بينه-وبين-plex). المطابقة تعني إن أخطاء Plex تطلع هنا بعد: في حلقات تطلع علامتها متأخرة، وحلقات ما يلقى لها علامة.

### خيار `--refine`

خيار إضافي يرجع لأول كرت في التتر، ويستعين بموسيقى النهاية وبالصورة اللي تتكرر في الحلقات المجاورة. غير الـ30 حلقة اللي فوق، راجعنا قبلها هالعينات بالصور، وكانت قبل ما نضيف مقارنة الصورة:

| العينة | بداية التتر |
|---|---|
| 18 حلقة، وحدة من كل مسلسل عربي | 16 صح، و2 بدري حوالي 3 ثواني |
| 12 حلقة من مسلسلات وبرامج ثانية | 9 صح، ووحدة بدري ثانيتين، و2 برامج مقابلات بدري من 6 إلى 35 ثانية |

بعد هالفحص صلحنا وحدة من الحلقتين العربيتين.

تشغّله كذا: `start-engine.cmd --refine`

### المقدمة

المقدمة في الـ18 العربية: البداية صح في كلها. النهاية بدري من ثانية إلى 4 ثواني في حلقتين، لأن كرت اسم الحلقة يتغير كل مرة.

المقدمة في الـ12 الثانية: لقاها في 9، منها 7 صح و2 فيها فرق، و3 ما لقى لها مقدمة.

العينة صغيرة، فجرّب على مسلسل واحد قبل كل المكتبة.

## حدود معروفة

- **الفيلم أو الفيديو المنفرد:** تتر بس. المقدمة تحتاج حلقتين غيرها على الأقل من نفس الموسم.
- **تتر قصير أو كتابته صغيرة وزحمة:** ممكن ما يلقاه أو يطلع متأخر، مثل Plex.
- **برامج المقابلات مع `--refine`:** ممكن يطلع التتر بدري إذا كان على الشاشة هاشتاق أو حسابات.
- **مقدمة مدموجة بالمشهد أو قصيرة:** ممكن ما يلقاها.
- **السرعة:** كشف التتر أخذ بالمتوسط 11.6 ثانية للحلقة على RTX 3080، و25.9 ثانية على المعالج i9-12900K (5 حلقات). مع المقدمة، أول حلقة من الموسم أخذت دقيقتين ونص لأنه يسمع الحلقات المجاورة، واللي بعدها من 18 إلى 30 ثانية. مقارنة الصوت تشتغل على المعالج. النتائج تنحفظ وما تنعاد.
- **الإصدارات:** مجرب على Emby 4.10.3 وJellyfin 12.4. إصدار ثاني ممكن يحتاج إعادة بناء.

## للمطورين

</div>

```bash
dotnet build emby -c Release -o out/emby
dotnet build jellyfin -c Release -o out/jellyfin
python -m unittest discover -s tests -p "test_units.py"
python tests/make_demo.py demo          # the invented season used in the pictures
python installer/build.py --version 0.4.0 --plugins out/plugins   # Windows only, both DLLs in out/plugins
```

<div dir="rtl">

الملفين `tests/emby_e2e.py` و`tests/jf_e2e.py` يجربون الإضافتين داخل حاويات Docker مؤقتة على مسلسل التجربة.

## الرخصة

رخصة المشروع GPL-3.0. نموذج كشف الكتابة هو [EAST](https://github.com/argman/EAST)، وينزل وقت التجهيز وما هو موجود داخل المستودع.

كشف التتر يتبع أسلوب Plex. المشروع مستقل، وما له علاقة رسمية بـ Plex أو Emby أو Jellyfin.

</div>
