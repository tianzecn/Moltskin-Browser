<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### ネイティブアンチディテクト指紋ブラウザ · ローカルファースト複数ウィンドウ AI スタジオ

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
  <strong>日本語</strong> ·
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

**Moltskin** は、独自パッチ適用済みの **Chromium `159.0.8154.59`**（**10 個の監査可能な C++ パッチ**）を基盤とするオープンソース・ローカルファーストのアンチディテクトブラウザおよびマルチウィンドウ AI 自動化スタジオです。プロファイル、Fernet 暗号化された認証情報、2FA シークレット、Cookie、AI メモリはすべてローカル（`SQLite WAL`）に保存され、**日本語・英語・中国語・スペイン語・ポルトガル語・フランス語**の 20 言語 UI を標準搭載しています。

---

## 主な特徴（v0.11）

1. **10 項目の Chromium C++ カーネルパッチ（`0001`–`0010`）**：`Runtime.enable` を一切使用しないステルス CDP、Blink ルートでの `navigator.webdriver` 除去、エッジ認識型 Canvas 微細ノイズ、無音維持 Audio 微細ノイズ、WebRTC プロキシ出口強制、Windows/macOS 独立タイムゾーン＆フォント制御。
2. **30 種類の内蔵プラットフォーム & 専用メールウィンドウ**：SNS（X, TikTok, Instagram, YouTube, Reddit, Discord, LinkedIn 等）、EC、AI に加え、**Gmail・Outlook・Proton・Yahoo・法人メール**に対応。ドメイン別の暗号化ログイン＆リアルタイム 6 桁 2FA 自動入力をサポート。
3. **AI Web スタジオ（BAN 防止・劣化防止 & 5 項目リアルタイム検証）**：**Claude, ChatGPT, Gemini, Grok, Perplexity, DeepSeek** 向けにホスト同一ネイティブ GPU 指紋、出口 IP ドリフトロック、住宅 ISP / データセンター ASN 判定を含む 5 項目環境チェックを提供。
4. **越境 EC 店舗分離 & Web スクレイピングスタジオ**：Amazon / Shopify / TikTok Shop 等の 1 店舗 1 固定 IP 分離と起動前 IP 検証、さらにキーワード検索・ページネーション・AI カスタム抽出・Markdown/スクリーンショット保存を備えたマルチウィンドウ回転スクレイパーを搭載。
5. **60fps 埋め込みライブウォール & 57+ ステルス MCP ツール**：OS フォーカスを奪わずに複数ウィンドウを同時操作。**Claude Code / OpenAI Codex / Cursor** から 1 行で接続可能。

---

## クイックスタート

- **macOS（未公証のプレビュー版 `.dmg`）**：Apple Silicon は [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg)、Intel は [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) をダウンロードし、`Applications` にドラッグ。Apple の公証を受けていないため、初回は右クリック →「開く」で起動してください（設定 → 表示言語から **日本語** に切替可能）。
- **Windows 10 / 11 x64（ポータブル `.zip`）**：[`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) を展開し、`Moltskin.exe` を起動。
- **ソースから起動 / 詳細なアーキテクチャ・MCP リファレンス**：デフォルトの英語版 [README.md](../../README.md) および [docs/API.md](../API.md) をご参照ください。

## ライセンスと免責事項

MIT License（[LICENSE](../../LICENSE)）。本プロジェクトはブラウザプライバシー工学および正当な QA・自動化研究のみを目的としており、適用される法令および第三者利用規約に違反する使用を固く禁じます。VPN やプロキシサービス自体は含まれません。
