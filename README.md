<div dir="rtl">

# SkipMark

يكتشف بداية الحلقة (المقدمة) ونهايتها (التتر) من الفيديو نفسه، ويعطي Emby وJellyfin علامات التخطي.

- **محلي بالكامل:** ما يرسل شي للإنترنت. التنزيل الوحيد هو نموذج كشف الكتابة وقت التجهيز.
- **ما يعتمد على اللغة:** يكشف مكان الكتابة وما يقراها، ومضبوط على مسلسلات عربية وأجنبية.
- **محرك واحد:** تستخدمه إضافة Emby وإضافة Jellyfin، وتقدر تشغله على أي ملف فيديو.

![زر تخطي المقدمة في Jellyfin](docs/images/jellyfin-skip-intro.png)

> الصور من مسلسل وهمي اسمه «مدينة الرمال»، مرسوم بالكود للتجربة.

## شلون يشتغل

![البداية](docs/images/how-intro.png)

![النهاية](docs/images/how-credits.png)

## التجهيز على ويندوز

تحتاج [Python](https://www.python.org/downloads/) 3.12 أو أحدث، وffmpeg. إذا عندك Emby أو Jellyfin مثبت على ويندوز، يستخدم ffmpeg اللي معاه.

1. نزّل المشروع من **Code → Download ZIP** وفك الضغط.
2. شغّل `setup.cmd` مرة وحدة. ينزّل المكتبات ونموذج الكتابة (97 ميجا).
3. شغّل `start-engine.cmd` وخله مفتوح. الإضافات تحتاجه وقت الكشف بس.

## إضافة Emby

1. نزّل `SkipMark.Emby.dll` من [Releases](../../releases)، وحطه في مجلد `programdata\plugins`، وأعد تشغيل Emby.
2. افتح إعدادات SkipMark من صفحة الإضافات:

![إعدادات Emby](docs/images/emby-settings.png)

| الخيار | معناه |
|---|---|
| Engine address | عنوان المحرك. خله مثل ما هو إذا Emby والمحرك على نفس الجهاز |
| Write markers | مطفي = تجربة، يكتب النتيجة في السجل بس. شغّله عشان يحفظ العلامات |
| Replace existing markers | مطفي = يعبّي الناقص بس. إذا شغلته يحفظ نسخة من القديم قبل ما يستبدله |
| Only this series | اسم مسلسل واحد للتجربة. فاضي = كل المكتبة |

3. من **Scheduled Tasks** شغّل `SkipMark: detect intros and credits`. وتشتغل لحالها كل يوم الساعة 4 الفجر.

![زر الحلقة التالية في Emby](docs/images/emby-next-episode.png)

- علامة نهاية في النصف الأول من الحلقة (مثل 0:00) يعتبرها غلط ويصلحها.
- النسخة الاحتياطية في `plugins\configurations\SkipMark\replaced-markers.tsv`.
- إذا عندك إضافة ثانية تكتب علامات النهاية، طفّ كشفها التلقائي عشان ما يتعارضون.
- زر Skip Intro يحتاج اشتراك Emby Premiere، وهذا [شرط من Emby نفسه](https://emby.media/support/articles/Intro-Skip.html). زر «الحلقة التالية» طلع لنا على خادم تجربة بدون اشتراك.

## إضافة Jellyfin

1. نزّل `SkipMark.Jellyfin.dll` من [Releases](../../releases)، وحطه في مجلد `plugins\SkipMark`، وأعد التشغيل.
2. من **Scheduled Tasks** شغّل `Media Segment Scan`.

![إعدادات Jellyfin](docs/images/jellyfin-settings.png)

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

راجعنا النتائج بصور من قبل وبعد كل علامة، على حلقات ما دخلت في ضبط المحرك:

| العينة | بداية التتر |
|---|---|
| 18 حلقة، وحدة من كل مسلسل عربي | 16 صح، و2 بدري حوالي 3 ثواني |
| 12 حلقة من مسلسلات وبرامج ثانية | 9 صح، ووحدة بدري ثانيتين، و2 برامج مقابلات بدري من 6 إلى 35 ثانية |

بعد هالفحص صلحنا وحدة من الحلقتين العربيتين.

المقدمة في الـ18 العربية: البداية صح في كلها. النهاية بدري من ثانية إلى 4 ثواني في حلقتين، لأن كرت اسم الحلقة يتغير كل مرة.

المقدمة في الـ12 الثانية: لقاها في 9، منها 7 صح و2 فيها فرق، و3 ما لقى لها مقدمة.

العينة صغيرة، فجرّب على مسلسل واحد قبل كل المكتبة.

## حدود معروفة

- **الفيلم أو الفيديو المنفرد:** تتر بس. المقدمة تحتاج حلقتين غيرها على الأقل من نفس الموسم.
- **برامج المقابلات:** ممكن يطلع التتر بدري إذا كان على الشاشة هاشتاق أو حسابات.
- **مقدمة مدموجة بالمشهد أو قصيرة:** ممكن ما يلقاها.
- **السرعة:** حوالي دقيقة إلى دقيقتين للحلقة على i9-12900K. النتائج تنحفظ وما تنعاد.
- **الإصدارات:** مجرب على Emby 4.10.3 وJellyfin 12.4. إصدار ثاني ممكن يحتاج إعادة بناء.

## للمطورين

</div>

```bash
dotnet build emby -c Release -o out/emby
dotnet build jellyfin -c Release -o out/jellyfin
python -m unittest discover -s tests -p "test_units.py"
python tests/make_demo.py demo          # the invented season used in the pictures
```

<div dir="rtl">

الملفين `tests/emby_e2e.py` و`tests/jf_e2e.py` يجربون الإضافتين داخل حاويات Docker مؤقتة على مسلسل التجربة.

## الرخصة

رخصة المشروع GPL-3.0. نموذج كشف الكتابة هو [EAST](https://github.com/argman/EAST)، وينزل وقت التجهيز وما هو موجود داخل المستودع.

المرحلة الأولى من كشف التتر تتبع أسلوب Plex. المشروع مستقل، وما له علاقة رسمية بـ Plex أو Emby أو Jellyfin.

</div>
