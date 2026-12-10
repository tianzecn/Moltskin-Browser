<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Нативный антидетект-браузер · Локальная мультиоконная AI-студия

<p>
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
  <strong>Русский</strong> ·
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
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** — это open-source антидетект-браузер и мультиоконная студия AI-автоматизации на базе кастомного **Chromium `159.0.8154.59`** (**10 открытый C++ патч ядра**). Все профили, зашифрованные `Fernet` пароли, ключи 2FA, Cookies и память ИИ хранятся **на 100% локально** (`SQLite WAL`), а интерфейс полностью переведён на **20 языков**, включая **русский**.

---

## Ключевые возможности (v0.11)

1. **10 C++ патч ядра Chromium (`0001`–`0010`)**: Стелс-управление по CDP в изолированном мире без `Runtime.enable`, удаление `navigator.webdriver` на уровне Blink, детерминированный микро-шум Canvas и Audio, принудительная маршрутизация WebRTC через прокси и изоляция часовых поясов и шрифтов.
2. **30 встроенных платформ и отдельные почтовые профили**: Полная поддержка соцсетей, маркетплейсов, AI-сервисов и почты (**Gmail, Outlook, Proton, Yahoo, корпоративная почта**) с биометрическим вводом без событий `paste` и живыми 6-значными кодами 2FA TOTP.
3. **AI Web Studio (защита от банов и деградации + 5-этапная проверка)**: Нативные профили для **Claude, ChatGPT, Gemini, Grok, Perplexity и DeepSeek** с реальным GPU хоста, защитой от смены IP и проверкой резидентских ISP / серверных ASN в один клик.
4. **Изоляция магазинов E-Commerce и парсер данных**: Строгая привязка 1 магазин = 1 статический IP (Amazon, Shopify, TikTok Shop, Shopee, eBay, Etsy) + ротационный мультиоконный парсер с поиском по ключам, пагинацией, AI-извлечением и экспортом в CSV/JSONL/Markdown.
5. **Встроенная стена экранов 60fps и 57+ стелс-инструментов MCP**: Управляйте десятками окон без перехвата системного курсора и подключайте **Claude Code, OpenAI Codex или Cursor** одной командой.

---

## Быстрый старт

- **macOS (предварительная сборка `.dmg` без нотаризации)**: Скачайте [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) для Apple Silicon или [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) для Intel и перетащите в `Applications`. Сборка не нотаризована Apple: при первом запуске нажмите правой кнопкой → «Открыть», затем выберите **Русский** в настройках.
- **Windows 10 / 11 x64 (портативный `.zip`)**: Распакуйте [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) и запустите `Moltskin.exe`.
- **Запуск из исходников и документация MCP / API**: См. [README.md](../../README.md) и [docs/API.md](../API.md).

## Лицензия и отказ от ответственности

MIT License ([LICENSE](../../LICENSE)). Проект предназначен исключительно для исследований приватности браузеров и легитимного тестирования/автоматизации. Программа не включает прокси или VPN-сервисы.
