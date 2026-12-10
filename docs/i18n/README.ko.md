<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### 네이티브 안티디텍트 지문 브라우저 · 로컬 퍼스트 멀티 윈도우 AI 스튜디오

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
  <strong>한국어</strong> ·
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

**Moltskin**은 자체 패치된 **Chromium `159.0.8154.59`**(**10개의 감사 가능한 C++ 커널 패치**)을 기반으로 구축된 오픈소스 로컬 퍼스트 안티디텍트 브라우저 및 멀티 윈도우 AI 자동화 스튜디오입니다. 모든 프로필, `Fernet` 암호화 자격 증명, 2FA 시크릿, 쿠키 및 AI 메모리는 **100% 로컬 기기**(`SQLite WAL`)에 저장되며, **한국어**를 포함한 **20개 국어 네이티브 UI**를 기본 지원합니다.

---

## 주요 기능 (v0.11)

1. **42개 Chromium C++ 커널 패치 (`0001`–`0010`)**: `Runtime.enable` 없는 스텔스 CDP 제어, Blink 루트 레벨 `navigator.webdriver` 제거, 엣지 인식 Canvas 미세 노이즈, 무음 보존 Audio 노이즈, WebRTC 프록시 강제 라우팅 및 독립 타임존·폰트 격리.
2. **30개 내장 플랫폼 & 전용 이메일 창**: SNS, 이커머스, AI 플랫폼 및 **Gmail · Outlook · Proton · Yahoo · 기업 메일** 전용 프로필과 실시간 6자리 2FA 및 클립보드 없는 생체 타이핑 자동 입력을 지원합니다.
3. **AI 웹 스튜디오 (차단·성능 저하 방지 & 5단계 실시간 점검)**: **Claude, ChatGPT, Gemini, Grok, Perplexity, DeepSeek** 전용 네이티브 GPU 지문, 고정 출구 IP 이탈 잠금, 가정용 ISP / 데이터센터 ASN 판별 기능을 제공합니다.
4. **글로벌 셀러 스토어 격리 & 웹 스크래핑 스튜디오**: Amazon / Shopify / TikTok Shop / Shopee 1스토어 1고정 IP 사전 검증 및 키워드 검색, 자동 페이지네이션, AI 추출, CSV/JSONL/Markdown 내보내기를 지원합니다.
5. **60fps 내장 라이브 뷰포트 & 57+ 스텔스 MCP 도구**: OS 포커스를 빼앗지 않고 여러 창을 동시 제어하며 **Claude Code / OpenAI Codex / Cursor**와 한 줄 명령으로 연동됩니다.

---

## 빠른 시작

- **macOS (공증되지 않은 프리뷰 `.dmg`)**: Apple Silicon은 [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg), Intel은 [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg)를 다운로드해 `Applications`로 드래그하세요. Apple 공증을 받지 않았으므로 처음 실행할 때는 우클릭 → '열기'를 사용하세요 (설정 → 언어에서 **한국어** 선택).
- **Windows 10 / 11 x64 (포터블 `.zip`)**: [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) 압축 해제 후 `Moltskin.exe`를 실행하세요.
- **소스 실행 및 상세 아키텍처 / MCP 레퍼런스**: [README.md](../../README.md) 및 [docs/API.md](../API.md)를 참고하세요.

## 라이선스 및 면책 조항

MIT License ([LICENSE](../../LICENSE)). 본 프로젝트는 브라우저 프라이버시 엔지니어링 및 합법적인 QA·자동화 연구 목적으로만 제공되며, 관련 법규 및 제3자 서비스 약관을 위반하는 사용을 금지합니다. VPN이나 프록시 서비스는 포함되어 있지 않습니다.
