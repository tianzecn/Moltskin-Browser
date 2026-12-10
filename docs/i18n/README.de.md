<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Nativer Anti-Detect-Browser · Local-First Multi-Fenster-KI-Studio

<p>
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
  <strong>Deutsch</strong> ·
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

**Moltskin** ist ein quelloffener, lokal arbeitender Anti-Detect-Browser und ein Multi-Fenster-KI-Automatisierungsstudio auf Basis eines gepatchten **Chromium `159.0.8154.59`** (**10 überprüfbare C++-Kernel-Patches**). Alle Profile, `Fernet`-verschlüsselten Zugangsdaten, 2FA-Geheimnisse, Cookies und KI-Kontexte verbleiben **zu 100 % lokal auf Ihrem Gerät** (`SQLite WAL`) — mit vollständiger Benutzeroberfläche in **20 Sprachen**, darunter **Deutsch**.

---

## Hauptfunktionen (v0.11)

1. **10 Chromium-C++-Kernel-Patches (`0001`–`0010`)**: Unsichtbare Isolated-World-CDP-Steuerung ohne `Runtime.enable`, native Entfernung von `navigator.webdriver`, deterministisches Canvas- & Audio-Mikrorauschen, erzwungene WebRTC-Proxy-Routen sowie Zeitzonen- und Schriftarten-Isolierung.
2. **30 integrierte Plattformen & dedizierte E-Mail-Profile**: Volle Unterstützung für Social Media, E-Commerce, KI sowie **Gmail, Outlook, Proton, Yahoo und geschäftliche E-Mails** inklusive biometrischem Autofill ohne `paste`-Events und Live-6-Stellen-2FA-Codes.
3. **KI-Web-Studio (Sperr- & Degradationsschutz + 5-Stufen-Live-Prüfung)**: Authentische Host-GPU-Profile für **Claude, ChatGPT, Gemini, Grok, Perplexity und DeepSeek** mit IP-Drift-Sperre und Wohn-ISP-/Rechenzentrums-ASN-Prüfung.
4. **E-Commerce-Shop-Isolierung & Web-Scraping-Studio**: Striktes 1-Shop-1-IP-Prinzip (Amazon, Shopify, TikTok Shop, Shopee, eBay, Etsy) plus rotierender Multi-Profil-Scraper mit Keyword-Suche, Auto-Paginierung, KI-Extraktion und CSV/JSONL/Markdown-Export.
5. **Eingebettete 60fps-Live-Ansicht & 57+ Stealth-MCP-Tools**: Steuern Sie mehrere Fenster parallel ohne Fokusverlust und verbinden Sie **Claude Code, OpenAI Codex oder Cursor** mit einem einzigen Befehl.

---

## Schnellstart

- **macOS (nicht notarisierte Vorschau-`.dmg`)**: [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) für Apple Silicon oder [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) für Intel herunterladen und in `Applications` ziehen. Der Build ist nicht von Apple notarisiert: beim ersten Start Rechtsklick → **Öffnen**, danach unter Einstellungen → Sprache **Deutsch** wählen.
- **Windows 10 / 11 x64 (portables `.zip`)**: [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) entpacken und `Moltskin.exe` starten.
- **Quellcode-Start & vollständige Architektur-/MCP-Dokumentation**: Siehe [README.md](../../README.md) und [docs/API.md](../API.md).

## Lizenz & Haftungsausschluss

MIT-Lizenz ([LICENSE](../../LICENSE)). Dieses Projekt dient ausschließlich der Browser-Datenschutzforschung sowie legitimen QA- und Automatisierungszwecken. Es enthält keine VPN- oder Proxy-Dienste.
