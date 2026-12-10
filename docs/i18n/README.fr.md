<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Navigateur Anti-Détection Natif · Studio IA Multi-Fenêtres Local-First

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
  <strong>Français</strong> ·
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

**Moltskin** est un navigateur anti-détection open source et un studio d'automatisation IA multi-fenêtres basé sur **Chromium `159.0.8154.59`** (**10 patchs C++ auditables**). Tous vos profils, identifiants chiffrés via `Fernet`, secrets 2FA, Cookies et mémoires IA restent **100 % en local sur votre machine** (`SQLite WAL`), avec une interface intégrée en **20 langues** (**English, Français, Español, Português, 简体中文, 日本語**).

---

## Points Clés (v0.11)

1. **10 Patchs C++ dans le Noyau Chromium (`0001`–`0010`)** : Contrôle CDP furtif sans `Runtime.enable`, suppression native de `navigator.webdriver`, micro-bruit déterministe sur les contours Canvas et l'Audio, routage WebRTC forcé via proxy et isolation des fuseaux horaires et polices.
2. **30 Plateformes Intégrées & Fenêtres E-mail Dédiées** : Réseaux sociaux, e-commerce, IA et **fenêtres e-mail dédiées** (`Gmail`, `Outlook`, `Proton`, `Yahoo`, `E-mail pro`) avec saisie biométrique sans événement `paste` et codes 2FA TOTP en direct.
3. **Studio IA Anti-Ban & Diagnostic en 5 Points** : Environnements durcis pour **Claude, ChatGPT, Gemini, Grok, Perplexity et DeepSeek** avec empreinte GPU native de l'hôte, verrouillage d'IP fixe et détection FAI résidentiel vs. datacenter.
4. **Isolation E-Commerce & Extracteur Web Multi-Modes** : 1 boutique = 1 IP dédiée (Amazon, Shopify, TikTok Shop, eBay, Etsy, Walmart) avec pré-vérification d'IP, ainsi qu'un extracteur web rotatif (URLs, recherche par mots-clés, sous-liens, extraction libre par prompt IA, archivage Markdown et captures PNG).
5. **Mur Vidéo 60fps & Serveur MCP Furtif (57+ Outils)** : Connectez **Claude Code, OpenAI Codex ou Cursor** en une commande.

---

## Démarrage Rapide

- **macOS (`.dmg` de prévisualisation non notarié)** : Téléchargez [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) pour Apple Silicon ou [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) pour Intel et glissez **`Moltskin`** dans **`Applications`**. Cette version n'est pas notariée par Apple : au premier lancement, clic droit → **Ouvrir**, puis sélectionnez **Français** dans *Paramètres → Langue*.
- **Windows 10 / 11 x64 (`.zip` portable)** : Téléchargez [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip), extrayez l'archive et lancez **`Moltskin.exe`**.
- **Documentation complète & SDK Python** : Consultez la documentation principale en anglais dans [README.md](../../README.md) et [docs/API.md](../API.md).

## Licence & Mentions Légales

MIT License ([LICENSE](../../LICENSE)). Développé exclusivement pour la recherche en ingénierie de confidentialité web, les tests QA multi-environnements et l'étude légitime d'automatisation. Aucun service VPN ou proxy n'est inclus.
