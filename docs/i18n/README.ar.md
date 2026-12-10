<div dir="rtl">
<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### متصفح البصمة الرقمية المضاد للكشف · استوديو ذكاء اصطناعي متعدد النوافذ محلي بالكامل

<p dir="ltr">
  <a href="https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.2-beta"><img src="https://img.shields.io/badge/Release-v0.13.2--beta-2563eb?style=flat-square" alt="Release v0.13.2-beta"></a>
  <img src="https://img.shields.io/badge/Chromium-159.0.8154.59_(10_Orthogonal_C%2B%2B_Patches)-0f172a?style=flat-square" alt="Chromium 159.0.8154.59">
  <img src="https://img.shields.io/badge/Platform-macOS_arm64_%7C_Windows_x64_%7C_Linux_x86__64-475569?style=flat-square" alt="Platform">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=flat-square" alt="MIT License"></a>
</p>

<p dir="ltr">
  <a href="../../README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.th.md">ไทย</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.fa.md">فارسی</a> ·
  <strong>العربية</strong>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** هو متصفح مضاد للكشف (Anti-Detect) مفتوح المصدر واستوديو أتمتة بالذكاء الاصطناعي متعدد النوافذ مبني على نواة **Chromium `159.0.8154.59`** المخصصة (**10 رقعة C++ قابلة للتدقيق**). تُحفظ جميع الملفات الشخصية وكلمات المرور المشفرة بـ `Fernet` ومفاتيح 2FA وملفات تعريف الارتباط وذاكرة الذكاء الاصطناعي **محلياً بنسبة 100%** (`SQLite WAL`)، مع دعم أصلي لـ **20 لغة واجهة** بما فيها **العربية (بتخطيط كامل من اليمين إلى اليسار RTL)**.

---

## أبرز المزايا (v0.11)

1. **10 رقعة C++ لنواة Chromium (`0001`–`0010`)**: تحكم CDP خفي بمعزل تام دون `Runtime.enable`، وإزالة `navigator.webdriver` من جذور Blink، وضجيج دقيق حتمي لـ Canvas والصوت، وحماية WebRTC عبر الوكيل، وعزل المناطق الزمنية والخطوط.
2. **30 منصة مدمجة ونوافذ بريد إلكتروني مستقلة**: دعم متكامل لمنصات التواصل والتجارة الإلكترونية والذكاء الاصطناعي وخدمات البريد (**Gmail وOutlook وProton وYahoo والبريد المؤسسي**) مع ملء تلقائي يحاكي الكتابة البشرية ورموز 2FA فورية.
3. **استوديو الويب للذكاء الاصطناعي (حماية من الحظر وفحص فوري من 5 مراحل)**: بصمة GPU أصلية مطابقة للجهاز لمنصات **Claude وChatGPT وGemini وGrok وPerplexity وDeepSeek** مع قفل ثبات عنوان IP وفحص مزود ISP السكني مقابل مراكز البيانات.
4. **عزل المتاجر الإلكترونية واستوديو استخراج البيانات**: متجر واحد = عنوان IP ثابت واحد (Amazon وShopify وTikTok Shop وEtsy وeBay) مع مستخرج بيانات متعدد النوافذ يدعم البحث بالكلمات المفتاحية والترقيم التلقائي وتصدير CSV/JSONL/Markdown.
5. **عرض حي مدمج بسرعة 60 إطاراً/ثانية و57+ أداة MCP خفية**: تحكم متوازٍ في عشرات النوافذ دون الاستحواذ على مؤشر النظام، مع ربط فوري بـ **Claude Code وOpenAI Codex وCursor** بأمر واحد.

---

## البدء السريع

- **macOS (ملف `.dmg` تجريبي غير موثّق من Apple)**: حمّل [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) لأجهزة Apple Silicon أو [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) لأجهزة Intel واسحبه إلى `Applications`. هذا الإصدار غير موثّق من Apple، لذا انقر بزر الفأرة الأيمن ← **فتح** عند التشغيل الأول، ثم اختر **العربية** من الإعدادات.
- **Windows 10 / 11 x64 (نسخة محمولة `.zip`)**: فك ضغط [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) وشغّل `Moltskin.exe`.
- **التشغيل من المصدر ومرجع المعمارية / MCP الكامل**: راجع [README.md](../../README.md) و[docs/API.md](../API.md).

## الترخيص وإخلاء المسؤولية

رخصة MIT ([LICENSE](../../LICENSE)). هذا المشروع مخصص حصرياً لأبحاث هندسة خصوصية المتصفحات واختبارات الجودة والأتمتة المشروعة، ولا يتضمن أي خدمات VPN أو بروكسي.

</div>
