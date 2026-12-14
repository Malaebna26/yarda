# خادم مزامنة ChronoSprint

خادم بسيط (Flask + SQLite) يستقبل نتائج السباقات من الأساتذة ويحفظها، مع التحقق من كل حقل ومنع التكرار.

## التشغيل محليا
```bash
pip install flask
export SYNC_API_KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
export SYNC_DB=./data.db
flask --app server.app run --port 8000
```

## نقاط النهاية
| الطريقة | المسار | الوصف |
|---|---|---|
| GET | `/api/health` | فحص الحالة (بدون مفتاح) |
| POST | `/api/races` | إرسال سباق. الترويسة `X-Api-Key` مطلوبة. يعيد 201 جديد، أو 200 إن كان مكررا |
| GET | `/api/races?class=...&limit=50` | قائمة السباقات مع تصفية اختيارية حسب القسم |

## الاختبار
```bash
python3 -m unittest server.tests.test_api -v
```

## ملاحظات للنشر
- **لا تضع `SYNC_API_KEY` في الكود أبدا**؛ احفظه كمتغير بيئة في الاستضافة.
- تشغيل الخادم خلف HTTPS فقط (مثلا عبر Nginx أو خدمة استضافة توفره).
- SQLite مناسب لعشرات المؤسسات؛ للتوسع لاحقا انقل الطبقة إلى PostgreSQL.
- البيانات المرسلة تخص قصّرا: قبل التشغيل الفعلي تأكد من الموافقة القانونية وحماية البيانات كما في `docs/RELEASE_CHECKLIST.md`.

## CORS
التطبيق يُرسل الطلبات من أصل `https://localhost` (داخل Android). الأصول المسموحة تُحدد بالمتغير:
```bash
export SYNC_CORS_ORIGINS="https://localhost,capacitor://localhost"
```
أي أصل غير مدرج يُرفض ولا يحصل على ترويسات CORS.

## خلف وكيل عكسي (Nginx وغيره)
```bash
export SYNC_TRUST_PROXY=1   # فقط إذا كان الوكيل الوحيد الذي يصل إلى الخادم
```
بدون هذا المتغير يُحسب الحد بعنوان الوكيل نفسه. مع تفعيله يُقرأ العنوان الحقيقي من `X-Forwarded-For`.
**لا تفعّله إذا كان الخادم مكشوفا مباشرة للإنترنت**، لأن العميل يستطيع عندها تزوير هذه الترويسة.
