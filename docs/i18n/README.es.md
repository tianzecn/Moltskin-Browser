<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Navegador Antidetección Nativo · Estudio IA Multi-Ventana Local-First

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
  <strong>Español</strong> ·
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

**Moltskin** es un navegador antidetección de código abierto y estudio de automatización IA multi-ventana basado en **Chromium `159.0.8154.59`** con **10 parches C++ auditables**. Todos los perfiles, contraseñas cifradas con `Fernet`, claves 2FA, Cookies y memorias IA permanecen **100 % en su equipo local** (`SQLite WAL`), con interfaz integrada en **20 idiomas** (**English, Español, Português, Français, 简体中文, 日本語**).

---

## Características Principales (v0.11)

1. **10 Parches C++ en el Kernel Chromium (`0001`–`0010`)**: Control CDP en mundo aislado sin `Runtime.enable`, eliminación raíz de `navigator.webdriver`, micro-ruido determinista en bordes de Canvas y Audio, protección estricta de IP WebRTC por proxy y aislamiento de zona horaria/fuentes.
2. **30 Plataformas Integradas y Ventanas de Correo**: Soporte nativo para redes sociales, e-commerce, IA y **ventanas de correo dedicadas** (`Gmail`, `Outlook`, `Proton`, `Yahoo`, `Correo corporativo`) con autocompletado biométrico sin eventos `paste` y códigos 2FA TOTP en vivo.
3. **Estudio IA Anti-Bloqueo y Diagnóstico de 5 Puntos**: Entornos estables para **Claude, ChatGPT, Gemini, Grok, Perplexity y DeepSeek** con huella GPU nativa del host, bloqueo ante cambio de IP y verificación en vivo de ISP residencial frente a centro de datos.
4. **Aislamiento de Tiendas E-Commerce y Extractor Web**: 1 tienda = 1 IP dedicada (Amazon, Shopify, TikTok Shop, eBay, Etsy, Walmart) con verificación previa de IP, más extractor web rotativo por URLs, búsqueda por palabras clave, subenlaces e instrucciones IA con exportación a CSV, JSONL y Markdown.
5. **Muro en Vivo a 60fps y Servidor MCP con 57+ Herramientas**: Conecte **Claude Code, OpenAI Codex o Cursor** en un comando.

---

## Inicio Rápido

- **macOS (`.dmg` de vista previa, sin notarizar)**: Descargue [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) para Apple Silicon o [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) para Intel y arrastre **`Moltskin`** a **`Applications`**. Esta versión no está notarizada por Apple: la primera vez, haga clic derecho → **Abrir**; luego cambie el idioma a **Español** en *Ajustes → Idioma de interfaz*.
- **Windows 10 / 11 x64 (`.zip` portátil)**: Descargue [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip), extraiga y ejecute **`Moltskin.exe`**.
- **Documentación técnica completa y SDK Python**: Consulte la versión principal en inglés en [README.md](../../README.md) y [docs/API.md](../API.md).

## Licencia y Aviso Legal

MIT License ([LICENSE](../../LICENSE)). Desarrollado exclusivamente para investigación de privacidad en navegadores, pruebas QA multi-entorno y estudio legítimo de automatización. No incluye servicios VPN ni proxies. El usuario asume plena responsabilidad por el cumplimiento legal aplicable.
