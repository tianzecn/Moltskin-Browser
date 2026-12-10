<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Trình duyệt Antidetect Nhân Chromium Riêng · Studio AI Đa Cửa Sổ Local-First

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
  <strong>Tiếng Việt</strong> ·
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

**Moltskin** là trình duyệt antidetect mã nguồn mở và studio tự động hóa AI đa cửa sổ được xây dựng trên nhân **Chromium `159.0.8154.59`** với **10 bản vá C++ có thể kiểm chứng**. Toàn bộ hồ sơ, mật khẩu mã hóa `Fernet`, khóa 2FA, Cookie và bộ nhớ AI đều lưu **100% cục bộ trên máy** (`SQLite WAL`), hỗ trợ giao diện bản địa hóa hoàn chỉnh bằng **20 ngôn ngữ** bao gồm **Tiếng Việt**.

---

## Tính năng nổi bật (v0.11)

1. **10 bản vá C++ nhân Chromium (`0001`–`0010`)**: Điều khiển CDP ẩn danh không dùng `Runtime.enable`, gỡ bỏ `navigator.webdriver` từ gốc Blink, nhiễu vi mô Canvas & Audio tất định, khóa WebRTC qua proxy và cách ly múi giờ / phông chữ.
2. **30 nền tảng tích hợp & cửa sổ Email riêng biệt**: Hỗ trợ đầy đủ mạng xã hội, sàn TMĐT, AI cùng **Gmail, Outlook, Proton, Yahoo, Email doanh nghiệp** với tự động điền sinh trắc học không sự kiện `paste` và mã 2FA 6 số trực tiếp.
3. **AI Web Studio (Chống khóa & chống giảm thông minh + Kiểm tra 5 bước)**: Hồ sơ chuẩn phần cứng thật cho **Claude, ChatGPT, Gemini, Grok, Perplexity, DeepSeek**, khóa chống nhảy IP và kiểm tra ISP dân cư / ASN máy chủ.
4. **Cách ly cửa hàng TMĐT & Studio Thu thập dữ liệu**: 1 cửa hàng = 1 IP tĩnh riêng (Amazon, Shopify, TikTok Shop, Shopee, Etsy, eBay) + trình cào dữ liệu xoay vòng tài khoản phụ với tìm kiếm từ khóa, phân trang tự động và xuất CSV/JSONL/Markdown.
5. **Màn hình điều khiển trực tiếp 60fps & 57+ công cụ MCP**: Điều khiển song song nhiều cửa sổ không chiếm chuột hệ thống, kết nối **Claude Code / OpenAI Codex / Cursor** chỉ với một dòng lệnh.

---

## Bắt đầu nhanh

- **macOS (`.dmg` bản xem trước, chưa công chứng)**: Tải [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) cho Apple Silicon hoặc [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) cho Intel, kéo vào `Applications`. Bản này chưa được Apple công chứng: lần đầu mở hãy nhấp chuột phải → **Mở**, rồi chọn **Tiếng Việt** trong phần Cài đặt.
- **Windows 10 / 11 x64 (bản portable `.zip`)**: Giải nén [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) và chạy `Moltskin.exe`.
- **Chạy từ mã nguồn & Tài liệu kiến trúc / MCP**: Xem [README.md](../../README.md) và [docs/API.md](../API.md).

## Giấy phép & Miễn trừ trách nhiệm

MIT License ([LICENSE](../../LICENSE)). Dự án chỉ phục vụ nghiên cứu bảo mật quyền riêng tư trình duyệt và kiểm thử/tự động hóa hợp pháp; không bao gồm dịch vụ VPN hay proxy.
