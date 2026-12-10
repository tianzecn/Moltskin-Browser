<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Natywna przeglądarka antydetekcyjna · Lokalne wielookienne studio AI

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
  <strong>Polski</strong> ·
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

**Moltskin** to otwartoźródłowa przeglądarka antydetekcyjna (Anti-Detect) oraz wielookienne studio automatyzacji AI zbudowane na bazie zmodyfikowanego **Chromium `159.0.8154.59`** (**10 weryfikowalnych łatek C++ jądra**). Wszystkie profile, hasła szyfrowane `Fernet`, klucze 2FA, pliki Cookie i pamięć AI pozostają **w 100% lokalnie na Twoim urządzeniu** (`SQLite WAL`), z pełnym interfejsem w **20 językach**, w tym po **polsku**.

---

## Najważniejsze funkcje (v0.11)

1. **10 łatek C++ jądra Chromium (`0001`–`0010`)**: Niewidoczne sterowanie CDP bez `Runtime.enable`, usunięcie `navigator.webdriver` u źródła w Blinku, deterministyczny mikroszum Canvas i Audio, wymuszona ochrona WebRTC przez proxy oraz izolacja stref czasowych i czcionek.
2. **30 wbudowanych platform i dedykowane okna poczty**: Pełna obsługa social media, e-commerce, AI oraz **Gmail, Outlook, Proton, Yahoo i poczty firmowej** z biometrycznym autouzupełnianiem bez zdarzeń `paste` i kodami 2FA na żywo.
3. **Studio AI Web (ochrona przed blokadą i 5-etapowy audyt na żywo)**: Natywne profile GPU hosta dla **Claude, ChatGPT, Gemini, Grok, Perplexity i DeepSeek** z blokadą zmiany IP oraz weryfikacją domowego ISP względem ASN centrum danych.
4. **Izolacja sklepów e-commerce i studio Web Scrapingu**: Zasada 1 sklep = 1 stałe IP (Amazon, Allegro/eBay, Shopify, TikTok Shop, Etsy) + rotacyjny scraper wielookienny z wyszukiwaniem słów kluczowych, autopaginacją i eksportem CSV/JSONL/Markdown.
5. **Wbudowany podgląd na żywo 60fps i 57+ narzędzi MCP**: Steruj wieloma oknami równolegle bez przejmowania kursora systemu i połącz **Claude Code, OpenAI Codex lub Cursor** jednym poleceniem.

---

## Szybki start

- **macOS (podglądowy obraz `.dmg` bez notaryzacji)**: Pobierz [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) dla Apple Silicon lub [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) dla Intel i przeciągnij do `Applications`. Ta wersja nie jest notaryzowana przez Apple: przy pierwszym uruchomieniu kliknij prawym przyciskiem → **Otwórz**, a następnie wybierz język **Polski** w ustawieniach.
- **Windows 10 / 11 x64 (wersja przenośna `.zip`)**: Rozpakuj [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) i uruchom `Moltskin.exe`.
- **Uruchamianie ze źródeł i dokumentacja MCP / API**: Zobacz [README.md](../../README.md) oraz [docs/API.md](../API.md).

## Licencja i wyłączenie odpowiedzialności

Licencja MIT ([LICENSE](../../LICENSE)). Projekt służy wyłącznie badaniom nad prywatnością przeglądarek oraz legalnym testom QA i automatyzacji; nie zawiera usług VPN ani proxy.
