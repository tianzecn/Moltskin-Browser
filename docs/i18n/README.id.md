<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Browser Anti-Deteksi Sidik Jari Native · Studio AI Multi-Jendela Local-First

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
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <strong>Bahasa Indonesia</strong> ·
  <a href="README.fa.md">فارسی</a> ·
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** adalah browser anti-deteksi sumber terbuka dan studio otomasi AI multi-jendela berbasis **Chromium `159.0.8154.59`** kustom (**10 patch C++ yang dapat diaudit**). Semua profil, kredensial terenkripsi `Fernet`, kunci 2FA, Cookie, dan memori AI disimpan **100% secara lokal** (`SQLite WAL`), lengkap dengan antarmuka asli dalam **20 bahasa** termasuk **Bahasa Indonesia**.

---

## Fitur Utama (v0.11)

1. **10 Patch Kernel C++ Chromium (`0001`–`0010`)**: Kontrol CDP siluman tanpa `Runtime.enable`, penghapusan `navigator.webdriver` di level Blink, mikro-noise deterministik Canvas & Audio, perlindungan WebRTC wajib proxy, serta isolasi zona waktu dan font.
2. **30 Platform Bawaan & Jendela Email Khusus**: Dukungan penuh media sosial, e-commerce, AI, serta **Gmail, Outlook, Proton, Yahoo, dan Email Kerja** dengan pengisian otomatis biometrik tanpa event `paste` dan kode 2FA 6 digit langsung.
3. **AI Web Studio (Anti-Blokir & Pemeriksaan Langsung 5 Tahap)**: Profil GPU asli perangkat untuk **Claude, ChatGPT, Gemini, Grok, Perplexity, dan DeepSeek** dengan kunci anti-loncat IP serta deteksi ISP residensial vs. ASN pusat data.
4. **Isolasi Toko E-Commerce & Studio Web Scraping**: 1 toko = 1 IP statis khusus (Amazon, Shopify, TikTok Shop, Shopee, Etsy, eBay) + scraper rotasi multi-akun dengan pencarian kata kunci, paginasi otomatis, ekstraksi AI, dan ekspor CSV/JSONL/Markdown.
5. **Dinding Layar Langsung 60fps & 57+ Alat MCP Siluman**: Kendalikan banyak jendela secara paralel tanpa mengambil alih kursor sistem dan hubungkan ke **Claude Code, OpenAI Codex, atau Cursor** dalam satu perintah.

---

## Mulai Cepat

- **macOS (`.dmg` pratinjau, belum dinotarisasi)**: Unduh [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) untuk Apple Silicon atau [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) untuk Intel, lalu seret ke `Applications`. Build ini belum dinotarisasi Apple: saat pertama kali dibuka, klik kanan → **Buka**, lalu pilih **Bahasa Indonesia** di Pengaturan.
- **Windows 10 / 11 x64 (portabel `.zip`)**: Ekstrak [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) dan jalankan `Moltskin.exe`.
- **Menjalankan dari Kode Sumber & Dokumentasi MCP / API**: Lihat [README.md](../../README.md) dan [docs/API.md](../API.md).

## Lisensi & Penafian

Lisensi MIT ([LICENSE](../../LICENSE)). Proyek ini ditujukan semata-mata untuk rekayasa privasi browser serta riset QA dan otomasi yang sah; tidak menyertakan layanan VPN atau proxy.
