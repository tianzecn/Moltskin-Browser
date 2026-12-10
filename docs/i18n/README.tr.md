<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Yerel Anti-Detect Parmak İzi Tarayıcısı · Local-First Çoklu Pencere YZ Stüdyosu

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
  <strong>Türkçe</strong> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.fa.md">فارسی</a> ·
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin**, özel yamalı **Chromium `159.0.8154.59`** (**10 denetlenebilir C++ çekirdek yaması**) üzerine inşa edilmiş açık kaynaklı, yerel öncelikli bir anti-detect tarayıcı ve çoklu pencere yapay zeka otomasyon stüdyosudur. Tüm profiller, `Fernet` ile şifrelenmiş parolalar, 2FA anahtarları, çerezler ve YZ belleği **%100 yerel cihazınızda** (`SQLite WAL`) saklanır ve **Türkçe** dahil **20 dilde** eksiksiz arayüz sunar.

---

## Öne Çıkan Özellikler (v0.11)

1. **10 Chromium C++ Çekirdek Yaması (`0001`–`0010`)**: `Runtime.enable` olmadan izole CDP kontrolü, Blink kök düzeyinde `navigator.webdriver` kaldırma, deterministik Canvas ve Ses mikro gürültüsü, proxy zorunlu WebRTC koruması ve saat dilimi/yazı tipi izolasyonu.
2. **30 Yerleşik Platform ve Özel E-posta Pencereleri**: Sosyal medya, e-ticaret, YZ ve **Gmail, Outlook, Proton, Yahoo, Kurumsal E-posta** için `paste` olayı bırakmayan biyometrik otomatik doldurma ve canlı 6 haneli 2FA kodları.
3. **YZ Web Stüdyosu (Engel Önleme & 5 Aşamalı Canlı Denetim)**: **Claude, ChatGPT, Gemini, Grok, Perplexity ve DeepSeek** için gerçek ana bilgisayar GPU parmak izi, IP kayma kilidi ve konut ISP / veri merkezi ASN doğrulaması.
4. **E-Ticaret Mağaza İzolasyonu ve Veri Kazıma Stüdyosu**: Amazon, Shopify, TikTok Shop, Etsy ve eBay için 1 mağaza = 1 sabit IP koruması ile anahtar kelime aramalı, otomatik sayfalamalı ve CSV/JSONL/Markdown çıktılı çoklu pencere kazıyıcı.
5. **60fps Canlı Ekran Duvarı ve 57+ Gizli MCP Aracı**: Sistem faresini kilitlemeden birden çok pencereyi yönetin; **Claude Code, OpenAI Codex veya Cursor** ile tek komutla bağlanın.

---

## Hızlı Başlangıç

- **macOS (onaylanmamış önizleme `.dmg`)**: Apple Silicon için [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) veya Intel için [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) dosyasını indirip `Applications` klasörüne sürükleyin. Bu sürüm Apple tarafından onaylanmadığından ilk açılışta sağ tıklayıp **Aç** seçin, ardından Ayarlar bölümünden **Türkçe** dilini seçin.
- **Windows 10 / 11 x64 (taşınabilir `.zip`)**: [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) arşivini çıkarın ve `Moltskin.exe` dosyasını çalıştırın.
- **Kaynaktan Çalıştırma ve Mimari / MCP Belgeleri**: [README.md](../../README.md) ve [docs/API.md](../API.md) dosyalarına göz atın.

## Lisans ve Sorumluluk Reddi

MIT Lisansı ([LICENSE](../../LICENSE)). Bu proje yalnızca tarayıcı gizliliği mühendisliği ve yasal QA/otomasyon araştırmaları içindir; herhangi bir VPN veya proxy hizmeti içermez.
