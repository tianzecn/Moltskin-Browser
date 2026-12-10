<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### Navegador Antidetecção Nativo · Estúdio IA Multi-Janela Local-First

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
  <strong>Português</strong> ·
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

**Moltskin** é um navegador antidetecção de código aberto e estúdio de automação IA multi-janela construído sobre o **Chromium `159.0.8154.59`** com **10 patches C++ auditáveis**. Todos os perfis, senhas criptografadas com `Fernet`, chaves 2FA, Cookies e memórias de IA permanecem **100% na sua máquina local** (`SQLite WAL`), com interface nativa em **20 idiomas** (**English, Português, Español, Français, 简体中文, 日本語**).

---

## Principais Recursos (v0.11)

1. **10 Patches C++ no Kernel Chromium (`0001`–`0010`)**: Controle CDP em mundo isolado sem `Runtime.enable`, remoção nativa de `navigator.webdriver`, micro-ruído determinístico em Canvas e Áudio, proteção WebRTC forçada por proxy e isolamento de fuso horário e fontes.
2. **30 Plataformas Integradas e Janelas de E-mail**: Suporte completo para redes sociais, lojas, IA e **janelas dedicadas de e-mail** (`Gmail`, `Outlook`, `Proton`, `Yahoo`, `E-mail corporativo`) com preenchimento biométrico sem eventos `paste` e códigos 2FA TOTP em tempo real.
3. **Estúdio IA Anti-Banimento e Diagnóstico de 5 Etapas**: Perfis nativos para **Claude, ChatGPT, Gemini, Grok, Perplexity e DeepSeek** com GPU nativa do host, trava contra mudança de IP e verificação em tempo real de ISP residencial vs. datacenter.
4. **Isolamento de Lojas E-Commerce e Extrator Web**: 1 loja = 1 IP dedicado (Amazon, Shopify, TikTok Shop, Shopee, Temu, eBay, Etsy, Walmart) + extração web rotativa por URLs, busca por palavras-chave, sublinks e prompts de IA com exportação CSV, JSONL e Markdown.
5. **Mural ao Vivo a 60fps e Servidor MCP com 57+ Ferramentas**: Conecte **Claude Code, OpenAI Codex ou Cursor** em um único comando.

---

## Início Rápido

- **macOS (`.dmg` de pré-visualização, não notarizado)**: Baixe [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) para Apple Silicon ou [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) para Intel e arraste **`Moltskin`** para **`Applications`**. Esta versão não é notarizada pela Apple: na primeira execução, clique com o botão direito → **Abrir**; depois altere o idioma para **Português** em *Configurações → Idioma da interface*.
- **Windows 10 / 11 x64 (`.zip` portátil)**: Baixe [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip), extraia e execute **`Moltskin.exe`**.
- **Documentação completa e SDK Python**: Consulte o guia principal em inglês em [README.md](../../README.md) e [docs/API.md](../API.md).

## Licença e Aviso Legal

MIT License ([LICENSE](../../LICENSE)). Desenvolvido estritamente para pesquisa de privacidade em navegadores, testes de QA multi-ambiente e estudo legítimo de automação. Não inclui serviços de VPN ou proxy.
