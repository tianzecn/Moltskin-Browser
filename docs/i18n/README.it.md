<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Browser Anti-Detect Nativo · Studio IA Multi-Finestra Local-First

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
  <strong>Italiano</strong> ·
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

**Moltskin** è un browser anti-detect open source e uno studio di automazione IA multi-finestra basato su **Chromium `159.0.8154.59`** personalizzato (**10 patch C++ verificabili del kernel**). Tutti i profili, le credenziali crittografate con `Fernet`, i segreti 2FA, i Cookie e la memoria IA restano **al 100% in locale sul tuo dispositivo** (`SQLite WAL`), con interfaccia nativa completa in **20 lingue**, incluso l'**italiano**.

---

## Funzionalità Principali (v0.11)

1. **10 Patch C++ del Kernel Chromium (`0001`–`0010`)**: Controllo CDP invisibile in mondo isolato senza `Runtime.enable`, rimozione nativa di `navigator.webdriver` in Blink, micro-rumore deterministico Canvas e Audio, instradamento WebRTC forzato su proxy e isolamento di fuso orario e font.
2. **30 Piattaforme Integrate e Finestre Email Dedicate**: Supporto completo per social media, e-commerce, IA e **Gmail, Outlook, Proton, Yahoo ed email aziendale** con compilazione biometrica senza eventi `paste` e codici 2FA a 6 cifre in tempo reale.
3. **AI Web Studio (Anti-Ban e Verifica Live in 5 Fasi)**: Profili GPU nativi dell'host per **Claude, ChatGPT, Gemini, Grok, Perplexity e DeepSeek** con blocco deriva IP e verifica ISP residenziale vs. ASN datacenter.
4. **Isolamento Negozi E-Commerce e Web Scraping Studio**: Regola 1 negozio = 1 IP statico (Amazon, Shopify, TikTok Shop, Shopee, eBay, Etsy) + scraper multi-finestra a rotazione con ricerca per parole chiave, paginazione automatica ed esportazione CSV/JSONL/Markdown.
5. **Muro Live a 60fps Integrato e 57+ Strumenti Stealth MCP**: Controlla decine di finestre in parallelo senza rubare il focus del sistema e collega **Claude Code, OpenAI Codex o Cursor** con un solo comando.

---

## Avvio Rapido

- **macOS (`.dmg` di anteprima, non autenticato)**: Scarica [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) per Apple Silicon o [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) per Intel e trascinalo in `Applications`. Questa build non è autenticata da Apple: al primo avvio fai clic destro → **Apri**, poi seleziona **Italiano** nelle Impostazioni.
- **Windows 10 / 11 x64 (portatile `.zip`)**: Estrai [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) e avvia `Moltskin.exe`.
- **Esecuzione da Sorgente e Documentazione Architettura / MCP**: Consulta [README.md](../../README.md) e [docs/API.md](../API.md).

## Licenza e Disclaimer

Licenza MIT ([LICENSE](../../LICENSE)). Questo progetto è destinato esclusivamente alla ricerca sull'ingegneria della privacy dei browser e a test QA/automazione legittimi; non include servizi VPN o proxy.
