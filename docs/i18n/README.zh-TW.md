<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### 自研 Chromium 158 防關聯指紋瀏覽器 · 本機優先多視窗 AI 並行中控

<p>
  <a href="https://github.com/tianzecn/Moltskin-Browser/releases/tag/v0.13.2-beta"><img src="https://img.shields.io/badge/Release-v0.13.2--beta-2563eb?style=flat-square" alt="Release v0.13.2-beta"></a>
  <img src="https://img.shields.io/badge/Chromium-159.0.8154.59_(10_Orthogonal_C%2B%2B_Patches)-0f172a?style=flat-square" alt="Chromium 159.0.8154.59">
  <img src="https://img.shields.io/badge/Platform-macOS_arm64_%7C_Windows_x64_%7C_Linux_x86__64-475569?style=flat-square" alt="Platform">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=flat-square" alt="MIT License"></a>
</p>

<p dir="ltr">
  <a href="../../README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <strong>繁體中文</strong> ·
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
  <a href="README.fa.md">فارسی</a> ·
  <a href="README.ar.md">العربية</a>
</p>

</div>

---

<p align="center">
  <img src="../screenshots/en/overview.png" width="100%" alt="Moltskin v0.11 Studio Overview">
</p>

**Moltskin** 是基於自研修補版 **Chromium `159.0.8154.59`**（內建 **10 個可稽核 C++ 源碼修補檔**）打造的開源防關聯指紋瀏覽器與多視窗 AI 自動化工作台。所有瀏覽器設定檔、`Fernet` 本機加密憑證、2FA 金鑰、Cookie 與 AI 獨立記憶均 **100% 儲存在本機**（`SQLite WAL`），原生內建 **20 種完整介面語言**（含繁體中文、簡體中文、English、日本語、한국어、Русский、Português、Tiếng Việt、Deutsch、Español、Français、Türkçe、Bahasa Indonesia）。

---

## 核心特性（v0.11）

1. **10 項 Chromium C++ 核心修補（`0001`–`0010`）**：零 `Runtime.enable` 隔離世界無痕 CDP 控制、Blink 底層移除 `navigator.webdriver`、邊緣感知 Canvas 微噪聲、靜音保護 Audio 微噪聲、WebRTC 強制走代理出口，以及跨平台獨立時區與字體隔離。
2. **30 種內建平台與獨立信箱視窗**：完整涵蓋社群矩陣、跨境電商、AI 平台與 **Gmail / Outlook / Proton / Yahoo / 企業信箱** 專用視窗，支援多網域加密帳密與即時 6 位數 2FA 自動擬人填入。
3. **AI 網頁工作台（防封鎖、防降智與 5 門禁即時檢測）**：為 **Claude、ChatGPT、Gemini、Grok、Perplexity、DeepSeek** 提供宿主原生 GPU 指紋、固定出口 IP 防飄移鎖定及住宅 ISP / 機房 ASN 即時檢測。
4. **跨境電商店鋪隔離與網頁擷取工作台**：Amazon / Shopify / TikTok Shop / Shopee 等一店一固定 IP 開店前安全檢測，搭配支援關鍵字搜尋、自動翻頁、子連結深挖與 AI 結構化擷取的多視窗輪替爬蟲。
5. **60fps 內嵌即時投屏牆與 57+ 無痕 MCP 工具**：不搶佔系統滑鼠鍵盤焦點即可並行操控多視窗，一行指令接入 **Claude Code / OpenAI Codex / Cursor**。

---

## 快速開始

- **macOS（未公證預覽版 `.dmg`）**：Apple Silicon 下載 [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg)，Intel 下載 [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg)，拖入 `Applications`。此版本未經 Apple 公證，首次啟動請在 Moltskin 上按右鍵 →「打開」，再於「設定 → 外觀與語言」切換為 **繁體中文**。
- **Windows 10 / 11 x64（免安裝 `.zip`）**：下載 [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) 解壓後執行 `Moltskin.exe`。
- **原始碼啟動與完整架構 / MCP 文件**：請參閱英文主文件 [README.md](../../README.md) 與 [docs/API.md](../API.md)。

## 開源授權與免責聲明

MIT License（[LICENSE](../../LICENSE)）。本專案僅供瀏覽器隱私工程與合法自動化測試研究使用，嚴禁違反所在地法規或第三方平台服務條款；本軟體不包含任何 VPN 或代理網路服務。
