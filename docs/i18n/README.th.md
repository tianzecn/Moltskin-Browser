<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### เบราว์เซอร์ป้องกันการตรวจจับลายนิ้วมือระดับเคอร์เนล · สตูดิโอ AI หลายหน้าต่างแบบ Local-First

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
  <strong>ไทย</strong> ·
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

**Moltskin** คือเบราว์เซอร์แอนตี้ดีเทกต์แบบโอเพนซอร์สและสตูดิโออัตโนมัติ AI หลายหน้าต่างที่พัฒนาบน **Chromium `159.0.8154.59`** รุ่นปรับแต่งพิเศษ (**แพตช์ C++ ที่ตรวจสอบได้ 42 รายการ**) ข้อมูลโปรไฟล์ รหัสผ่านเข้ารหัส `Fernet` รหัส 2FA คุกกี้ และหน่วยความจำ AI ทั้งหมดจัดเก็บ **ในเครื่องของคุณ 100%** (`SQLite WAL`) พร้อมรองรับอินเทอร์เฟซ **20 ภาษา** รวมถึง **ภาษาไทย** อย่างสมบูรณ์

---

## จุดเด่นสำคัญ (v0.11)

1. **แพตช์เคอร์เนล Chromium C++ 42 รายการ (`0001`–`0010`)**: ควบคุม CDP แบบไร้ร่องรอยโดยไม่ใช้ `Runtime.enable` ลบ `navigator.webdriver` ตั้งแต่ระดับ Blink สัญญาณรบกวนไมโคร Canvas และ Audio แบบคงที่ บังคับเส้นทาง WebRTC ผ่านพร็อกซี และแยกเขตเวลากับฟอนต์อิสระ
2. **30 แพลตฟอร์มในตัวและหน้าต่างอีเมลแยกเฉพาะ**: รองรับโซเชียลมีเดีย อีคอมเมิร์ซ AI และ **Gmail, Outlook, Proton, Yahoo, อีเมลองค์กร** พร้อมระบบกรอกรหัสผ่านแบบจำลองมนุษย์ไร้เหตุการณ์ `paste` และรหัส 2FA 6 หลักแบบเรียลไทม์
3. **AI Web Studio (ป้องกันโดนแบนและตรวจสอบสด 5 ขั้นตอน)**: โปรไฟล์ GPU จริงของเครื่องสำหรับ **Claude, ChatGPT, Gemini, Grok, Perplexity และ DeepSeek** พร้อมล็อกป้องกัน IP เปลี่ยนและตรวจสอบ ISP บ้านเทียบกับดาต้าเซ็นเตอร์
4. **แยกร้านค้าอีคอมเมิร์ซและสตูดิโอเก็บข้อมูลเว็บ**: 1 ร้านค้า = 1 IP คงที่ (Amazon, Shopify, TikTok Shop, Shopee, Etsy, eBay) พร้อมระบบดึงข้อมูลหมุนเวียนหลายหน้าต่าง ค้นหาตามคีย์เวิร์ด แบ่งหน้าอัตโนมัติ และส่งออก CSV/JSONL/Markdown
5. **หน้าจอควบคุมสด 60fps และเครื่องมือ MCP กว่า 57 รายการ**: ควบคุมหลายหน้าต่างพร้อมกันโดยไม่แย่งเมาส์ระบบ เชื่อมต่อ **Claude Code, OpenAI Codex หรือ Cursor** ด้วยคำสั่งเดียว

---

## เริ่มต้นใช้งานอย่างรวดเร็ว

- **macOS (`.dmg` รุ่นพรีวิว ยังไม่ผ่านการรับรองจาก Apple)**: ดาวน์โหลด [`Moltskin-0.13.1-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-arm64.dmg) สำหรับ Apple Silicon หรือ [`Moltskin-0.13.1-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.1-beta/Moltskin-0.13.1-beta-macOS-x86_64.dmg) สำหรับ Intel แล้วลากเข้า `Applications` ครั้งแรกให้คลิกขวา → **เปิด** จากนั้นเลือกภาษา **ไทย** ในการตั้งค่า
- **Windows 10 / 11 x64 (แบบพกพา `.zip`)**: แตกไฟล์ [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) แล้วเปิด `Moltskin.exe`
- **รันจากซอร์สโค้ดและเอกสารสถาปัตยกรรม / MCP**: ดูที่ [README.md](../../README.md) และ [docs/API.md](../API.md)

## สัญญาอนุญาตและข้อจำกัดความรับผิดชอบ

สัญญาอนุญาต MIT ([LICENSE](../../LICENSE)) โครงการนี้จัดทำขึ้นเพื่อการวิจัยวิศวกรรมความเป็นส่วนตัวของเบราว์เซอร์และระบบอัตโนมัติ/QA ที่ถูกกฎหมายเท่านั้น ไม่รวมบริการ VPN หรือพร็อกซี
