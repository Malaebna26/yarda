# التوقيع وبناء ملفات الإصدار

## الملفات
- `android/keystore/chronosprint-release.jks` — مفتاح التوقيع (**سرّي جدا**).
- `android/keystore.properties` — كلمات المرور ومسار المفتاح (**سرّي**).

**هذان الملفان غير موجودين في Git عمدا** (مُدرجان في `.gitignore`). احفظ نسخة احتياطية منهما في مكانين آمنين،
و**فقدانهما يعني أنك لن تستطيع تحديث التطبيق أبدا** إذا لم تفعّل Play App Signing.

## الخطوات
1. انسخ `keystore/` و`keystore.properties` إلى مجلد `android/` داخل المشروع.
2. بعد `npx cap add android` أضف محتوى `docs/android-signing.gradle` إلى `android/app/build.gradle`.
3. شغّل من جذر المشروع:
   ```bash
   bash scripts/build_release.sh
   ```
4. الناتج:
   - `android/app/build/outputs/bundle/release/app-release.aab` للرفع على Google Play.
   - `android/app/build/outputs/apk/release/app-release.apk` للتثبيت المباشر على الهواتف والتجربة.

## نصائح مهمة
- **فعّل Play App Signing** عند أول رفع على Google Play. عندها تحتفظ Google بمفتاح التطبيق النهائي،
  ويبقى مفتاحك هذا "مفتاح الرفع" فقط، فإذا ضاع يمكن استبداله عبر الدعم.
- عند كل إصدار جديد ارفع `versionCode` في `android/app/build.gradle` (رقم يزيد دائما)، و`versionName` للعرض.
- لا ترسل ملف `.jks` عبر البريد أو واتساب؛ احفظه في مكان مشفر فقط.
