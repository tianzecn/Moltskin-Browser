# Moltskin Chromium `159.0.8154.59` — Public Fingerprint Detector Verification Report

- **Tested At**: `2026-12-06 20:47:26 +08:00` (`2026-12-06T12:47:26Z`)
- **Kernel**: Moltskin Patched Chromium `159.0.8154.59` (10 orthogonal C++ subsystem patches)
- **Host & Profile Preset**: `macOS arm64` same-OS native GPU preset · `browser_timezone=Asia/Tokyo` (aligned to exit IP) · `browser_language=en-US` · `chromium_canvas_noise=True` · `chromium_audio_noise=True` · `webrtc_policy=disabled`

---

## 1. BrowserScan Live Result — `100%` Authenticity · `Bot Detection: No`

<p align="center">
  <img src="screenshots/browserscan-159.png" width="100%" alt="BrowserScan 100% fingerprint authenticity on Moltskin Chromium 159.0.8154.59">
</p>

| Check | Measured Result |
| :--- | :--- |
| **Browser Fingerprint Authenticity** | **`100%`** |
| **Bot Detection** | **`No`** |
| **Browser Version** | `Chrome 159.0.8154.59` |
| **Platform** | `Mac OS 14.6.0` |
| **IP Time Zone / Browser Time Zone** | `Asia/Tokyo` (aligned) |
| **Language** | `English (United States) (en-US)` |
| **Proxy Header Leak** | `No` |

---

## 2. CreepJS Live Result — `0% Headless` · `0% Stealth` · `Confidence: High`

<p align="center">
  <img src="screenshots/creepjs-159.png" width="100%" alt="CreepJS 0% headless and 0% stealth on Moltskin Chromium 159.0.8154.59">
</p>

| Check | Measured Result |
| :--- | :--- |
| **Headless Score** | **`0% headless`** (`52defe05`) |
| **Stealth / Tamper Detection** | **`0% stealth`** (`0c019315`) |
| **Resistance Flags** | `privacy: unknown · security: unknown · mode: unknown · extension: unknown` |
| **Window ↔ ServiceWorker Consistency** | **`confidence: high`** — `Asia/Tokyo (-540)` & `en-US` aligned in both Window & `ServiceWorkerGlobalScope` |
| **UA-CH (`userAgentData`)** | `Google Chrome 159 (159.0.8154.59)` (zero `HeadlessChrome` / blank brand leak) |
| **WebRTC Local IP Leak** | `host connection: blocked · stun connection: blocked` |
| **GPU Renderer** | Native host Metal renderer (`Google Inc. (Apple)`) |

---

## 3. Honest Scope & Limitations

- **What these results prove**: On public cross-API fingerprint detectors (**BrowserScan** and **CreepJS**), Moltskin Chromium `159.0.8154.59` with IP-aligned timezone and same-OS native GPU achieves **100% authenticity**, **0% headless**, **0% stealth detection**, and **Window ↔ ServiceWorker parity**, even with per-profile deterministic Canvas/Audio perturbation enabled.
- **What these results do NOT claim**: Public fingerprint test sites verify **browser-layer consistency and automation-leak suppression**. Commercial WAFs and platform risk systems (e.g., Cloudflare, DataDome, social/e-commerce risk engines) additionally evaluate **IP reputation (residential vs. datacenter), account history, and behavioral patterns**, which no browser engine alone can guarantee.
