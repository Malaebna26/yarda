#!/usr/bin/env bash
# يبني ملف AAB (للرفع على Google Play) و APK (للتثبيت المباشر) الموقّعين.
# الشروط: Node.js 20+ ، JDK 17+ ، Android Studio مع Android SDK ،
#         وملفا التوقيع داخل مجلد android/ (انظر docs/SIGNING.md).
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f android/keystore.properties ] || [ ! -f android/keystore/chronosprint-release.jks ]; then
  echo "✖ ملفات التوقيع غير موجودة. ضع keystore.properties و keystore/ داخل android/ ثم أعد التشغيل."
  exit 1
fi

echo "▶ 1/5 تثبيت الحزم"
npm install

echo "▶ 2/5 نسخ مكتبة Excel المحلية"
npm run prepare:vendor

echo "▶ 3/5 إنشاء مشروع أندرويد (مرة واحدة) ومزامنة الويب"
[ -d android ] || npx cap add android
npx cap sync android

echo "▶ 4/5 توليد الأيقونات وشاشة الإطلاق من مجلد resources/"
npx @capacitor/assets generate --android \
  --iconBackgroundColor '#0a1f4d' --iconBackgroundColorDark '#0a1f4d' \
  --splashBackgroundColor '#0a1f4d' --splashBackgroundColorDark '#0a1f4d'

echo "▶ 5/5 بناء AAB و APK الموقّعين"
( cd android && ./gradlew clean bundleRelease assembleRelease )

echo
echo "✔ تم. الملفات:"
echo "  AAB (Google Play): android/app/build/outputs/bundle/release/app-release.aab"
echo "  APK (تثبيت مباشر): android/app/build/outputs/apk/release/app-release.apk"
