<div dir="rtl">
<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### مرورگر بومی ضدتشخیص اثرانگشت · استودیوی هوش مصنوعی چندپنجره‌ای محلی

<p dir="ltr">
  <a href="https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.1-beta"><img src="https://img.shields.io/badge/Release-v0.13.1--beta-2563eb?style=flat-square" alt="Release v0.13.1-beta"></a>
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
  <strong>فارسی</strong> ·
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** یک مرورگر ضدتشخیص (Anti-Detect) متن‌باز و استودیوی اتوماسیون هوش مصنوعی چندپنجره‌ای مبتنی بر هسته سفارشی **Chromium `159.0.8154.59`** (**۴۲ پچ هسته C++ قابل ممیزی**) است. تمامی پروفایل‌ها، رمزهای عبور رمزنگاری‌شده با `Fernet`، کلیدهای 2FA، کوکی‌ها و حافظه هوش مصنوعی **۱۰۰٪ به‌صورت محلی روی دستگاه شما** (`SQLite WAL`) ذخیره می‌شوند و رابط کاربری به‌طور کامل از **۲۰ زبان زنده دنیا** از جمله **فارسی (همراه با چیدمان بومی راست‌به‌چپ RTL)** پشتیبانی می‌کند.

---

## ویژگی‌های کلیدی (v0.11)

1. **۴۲ پچ هسته C++ در Chromium (`0001`–`0010`)**: کنترل مخفی CDP بدون `Runtime.enable`، حذف بومی `navigator.webdriver` در سطح Blink، نویز میکرو قطعی Canvas و Audio، مسیریابی اجباری WebRTC از طریق پروکسی و جداسازی منطقه زمانی و فونت‌ها.
2. **۳۰ پلتفرم داخلی و پنجره‌های اختصاصی ایمیل**: پشتیبانی کامل از شبکه‌های اجتماعی، فروشگاه‌های آنلاین، سرویس‌های هوش مصنوعی و **Gmail، Outlook، Proton، Yahoo و ایمیل سازمانی** همراه با تکمیل خودکار زیست‌سنجی بدون رویداد `paste` و کدهای زنده ۶ رقمی 2FA.
3. **استودیوی وب هوش مصنوعی (ضد مسدودی و بررسی زنده ۵ مرحله‌ای)**: پروفایل‌های بومی GPU واقعی میزبان برای **Claude، ChatGPT، Gemini، Grok، Perplexity و DeepSeek** با قفل جلوگیری از تغییر IP و تشخیص ISP خانگی در برابر دیتاسنتر.
4. **جداسازی فروشگاه‌های تجارت الکترونیک و استودیوی استخراج داده**: ۱ فروشگاه = ۱ آی‌پی ثابت (Amazon، Shopify، TikTok Shop، Etsy، eBay) + خزنده چرخشی چندپنجره‌ای با جستجوی کلیدواژه، صفحه‌بندی خودکار و خروجی CSV/JSONL/Markdown.
5. **دیوار تصویر زنده ۶۰ فریم و ۵۷+ ابزار مخفی MCP**: کنترل هم‌زمان ده‌ها پنجره بدون اشغال نشانگر سیستم و اتصال یک‌خطی به **Claude Code، OpenAI Codex یا Cursor**.

---

## شروع سریع

- **macOS (نسخه پیش‌نمایش `.dmg` بدون تأیید اپل)**: برای Apple Silicon فایل [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) و برای Intel فایل [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) را دانلود کرده و به پوشه `Applications` بکشید. این نسخه توسط اپل تأیید (notarize) نشده است؛ بار اول روی برنامه راست‌کلیک کرده و **Open** را بزنید، سپس در تنظیمات زبان **فارسی** را انتخاب کنید.
- **Windows 10 / 11 x64 (نسخه قابل حمل `.zip`)**: فایل [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) را استخراج و `Moltskin.exe` را اجرا کنید.
- **اجرا از سورس و مستندات کامل معماری / MCP**: به [README.md](../../README.md) و [docs/API.md](../API.md) مراجعه کنید.

## مجوز و سلب مسئولیت

مجوز MIT ([LICENSE](../../LICENSE)). این پروژه صرفاً برای پژوهش‌های مهندسی حریم خصوصی مرورگر و تست و اتوماسیون قانونی ارائه شده و شامل هیچ‌گونه سرویس VPN یا پروکسی نیست.

</div>
