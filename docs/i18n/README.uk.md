<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Нативний антидетект-браузер · Локальна багатовіконна AI-студія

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
  <strong>Українська</strong> ·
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
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** — це відкритий антидетект-браузер та багатовіконна студія AI-автоматизації на базі модифікованого **Chromium `159.0.8154.59`** (**10 відкритий C++ патч ядра**). Усі профілі, зашифровані `Fernet` паролі, ключі 2FA, Cookies та пам'ять ШІ зберігаються **на 100% локально на вашому пристрої** (`SQLite WAL`), а інтерфейс повністю локалізовано **20 мовами**, включно з **українською**.

---

## Ключові можливості (v0.11)

1. **10 C++ патч ядра Chromium (`0001`–`0010`)**: Стелс-керування через CDP в ізольованому світі без `Runtime.enable`, видалення `navigator.webdriver` на рівні Blink, детермінований мікрошум Canvas і Audio, примусова маршрутизація WebRTC через проксі та ізоляція часових поясів і шрифтів.
2. **30 вбудованих платформ та окремі поштові вікна**: Повна підтримка соцмереж, маркетплейсів, AI-сервісів та пошти (**Gmail, Outlook, Proton, Yahoo, корпоративна пошта**) з біометричним автозаповненням без подій `paste` і живими 6-значними кодами 2FA TOTP.
3. **AI Web Studio (захист від банів і деградації + 5-етапна перевірка)**: Нативні профілі для **Claude, ChatGPT, Gemini, Grok, Perplexity та DeepSeek** із реальним GPU хоста, блокуванням зміни IP та перевіркою резидентських ISP проти серверних ASN.
4. **Ізоляція магазинів E-Commerce та веб-скрейпінг**: Суворе правило 1 магазин = 1 статичний IP (Amazon, Shopify, TikTok Shop, Shopee, Etsy, eBay) + ротаційний парсер із пошуком за ключовими словами, автопагінацією та експортом у CSV/JSONL/Markdown.
5. **Вбудована стіна екранів 60fps та 57+ стелс-інструментів MCP**: Керуйте десятками вікон без перехоплення системного курсора та підключайте **Claude Code, OpenAI Codex або Cursor** однією командою.

---

## Швидкий старт

- **macOS (попередня збірка `.dmg` без нотаризації)**: Завантажте [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) для Apple Silicon або [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) для Intel і перетягніть у `Applications`. Збірка не нотаризована Apple: під час першого запуску натисніть правою кнопкою → «Відкрити», потім оберіть **Українська** в налаштуваннях.
- **Windows 10 / 11 x64 (портативний `.zip`)**: Розпакуйте [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) і запустіть `Moltskin.exe`.
- **Запуск із вихідного коду та документація MCP / API**: Див. [README.md](../../README.md) та [docs/API.md](../API.md).

## Ліцензія та застереження

Ліцензія MIT ([LICENSE](../../LICENSE)). Проєкт призначений виключно для досліджень приватності браузерів і легітимного QA/автоматизації та не містить сервісів VPN або проксі.
