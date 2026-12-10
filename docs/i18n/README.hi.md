<div align="center">

<picture>
  <img src="../logo-wordmark.svg" width="290" alt="Moltskin">
</picture>

### नेटिव एंटी-डिटेक्ट फ़िंगरप्रिंट ब्राउज़र · लोकल-फ़र्स्ट मल्टी-विंडो AI स्टूडियो

<p dir="ltr">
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
  <strong>हिन्दी</strong> ·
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

**Moltskin** कस्टम-पैच किए गए **Chromium `159.0.8154.59`** (**10 ऑडिट योग्य C++ कर्नेल पैच**) पर निर्मित एक ओपन-सोर्स, लोकल-फ़र्स्ट एंटी-डिटेक्ट ब्राउज़र और मल्टी-विंडो AI ऑटोमेशन स्टूडियो है। सभी प्रोफ़ाइल, `Fernet`-एन्क्रिप्टेड पासवर्ड, 2FA कुंजियाँ, कुकीज़ और AI मेमोरी **100% आपके लोकल डिवाइस पर** (`SQLite WAL`) सुरक्षित रहती हैं, और इसमें **हिन्दी** सहित **20 भाषाओं** का पूर्ण नेटिव इंटरफ़ेस शामिल है।

---

## मुख्य विशेषताएँ (v0.11)

1. **10 Chromium C++ कर्नेल पैच (`0001`–`0010`)**: बिना `Runtime.enable` के आइसोलेटेड-वर्ल्ड स्टेल्थ CDP नियंत्रण, Blink स्तर पर `navigator.webdriver` हटाना, नियतात्मक Canvas और Audio सूक्ष्म नॉइज़, प्रॉक्सी-अनिवार्य WebRTC सुरक्षा तथा टाइमज़ोन व फ़ॉन्ट अलगाव।
2. **30 इन-बिल्ट प्लेटफ़ॉर्म और समर्पित ईमेल विंडो**: सोशल मीडिया, ई-कॉमर्स, AI और **Gmail, Outlook, Proton, Yahoo व कॉर्पोरेट ईमेल** के लिए बिना `paste` इवेंट के बायोमेट्रिक ऑटोफ़िल और लाइव 6-अंकीय 2FA कोड।
3. **AI वेब स्टूडियो (एंटी-बैन सुरक्षा और 5-चरणीय लाइव जाँच)**: **Claude, ChatGPT, Gemini, Grok, Perplexity और DeepSeek** के लिए असली होस्ट GPU प्रोफ़ाइल, IP बदलाव लॉक और रेज़िडेंशियल ISP बनाम डेटासेंटर ASN जाँच।
4. **ई-कॉमर्स स्टोर अलगाव और वेब स्क्रैपिंग स्टूडियो**: 1 स्टोर = 1 स्थिर IP (Amazon, Shopify, TikTok Shop, Shopee, Etsy, eBay) + कीवर्ड खोज, ऑटो-पेजिनेशन, AI एक्सट्रैक्शन और CSV/JSONL/Markdown एक्सपोर्ट के साथ मल्टी-विंडो स्क्रैपर।
5. **60fps लाइव व्यूपोर्ट वॉल और 57+ स्टेल्थ MCP टूल्स**: सिस्टम माउस रोके बिना कई विंडो एक साथ नियंत्रित करें और एक कमांड में **Claude Code, OpenAI Codex या Cursor** से जोड़ें।

---

## त्वरित शुरुआत

- **macOS (बिना नोटराइज़ेशन वाला प्रीव्यू `.dmg`)**: Apple Silicon के लिए [`Moltskin-0.13.2-beta-macOS-arm64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-arm64.dmg) या Intel के लिए [`Moltskin-0.13.2-beta-macOS-x86_64.dmg`](https://github.com/tianzecn/Moltskin-Browser/releases/download/v0.13.2-beta/Moltskin-0.13.2-beta-macOS-x86_64.dmg) डाउनलोड करें और `Applications` में ड्रैग करें। यह बिल्ड Apple से नोटराइज़्ड नहीं है, इसलिए पहली बार राइट-क्लिक → **Open** से खोलें, फिर सेटिंग्स में **हिन्दी** चुनें।
- **Windows 10 / 11 x64 (पोर्टेबल `.zip`)**: [`Moltskin-0.9.0-beta.2-Windows-x64.zip`](https://github.com/yushui2022/Moltskin-Browser/releases/download/v0.9.0-beta.2-windows.1/Moltskin-0.9.0-beta.2-Windows-x64.zip) अनज़िप करें और `Moltskin.exe` चलाएँ।
- **सोर्स कोड से चलाना और आर्किटेक्चर / MCP दस्तावेज़**: [README.md](../../README.md) और [docs/API.md](../API.md) देखें।

## लाइसेंस और अस्वीकरण

MIT लाइसेंस ([LICENSE](../../LICENSE))। यह प्रोजेक्ट केवल ब्राउज़र गोपनीयता इंजीनियरिंग और वैध QA व ऑटोमेशन अनुसंधान के लिए है; इसमें कोई VPN या प्रॉक्सी सेवा शामिल नहीं है।
