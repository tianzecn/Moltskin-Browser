/* Moltskin Control Panel 20-Language Engine (with RTL/LTR Layout Switching)
 * Supported: zh-CN, zh-TW, en, ja, ko, ru, uk, pt, vi, th, hi, de, es, fr, it, pl, tr, id, fa, ar
 * Strictly UI-only (stored in panel localStorage); never touches browser
 * profile fingerprint settings, --moltskin-locale, or proxy regions.
 */
(function () {
  "use strict";

  const STORAGE_KEY = "moltskin_ui_lang";
  const SUPPORTED = [
    { code: "zh-CN", label: "简体中文", short: "简中" },
    { code: "zh-TW", label: "繁體中文", short: "繁中" },
    { code: "en", label: "English", short: "EN" },
    { code: "ja", label: "日本語", short: "日本語" },
    { code: "ko", label: "한국어", short: "한국어" },
    { code: "ru", label: "Русский", short: "RU" },
    { code: "pt", label: "Português", short: "PT" },
    { code: "vi", label: "Tiếng Việt", short: "VI" },
    { code: "de", label: "Deutsch", short: "DE" },
    { code: "es", label: "Español", short: "ES" },
    { code: "fr", label: "Français", short: "FR" },
    { code: "tr", label: "Türkçe", short: "TR" },
    { code: "id", label: "Bahasa Indonesia", short: "ID" },
    { code: "th", label: "ไทย", short: "TH" },
    { code: "uk", label: "Українська", short: "UK" },
    { code: "hi", label: "हिन्दी", short: "HI" },
    { code: "pl", label: "Polski", short: "PL" },
    { code: "it", label: "Italiano", short: "IT" },
    { code: "fa", label: "فارسی", short: "FA", dir: "rtl" },
    { code: "ar", label: "العربية", short: "AR", dir: "rtl" },
  ];
  const RTL_LANGS = new Set(["fa", "ar"]);
  const SUPPORTED_CODES = new Set(SUPPORTED.map((x) => x.code));

  // Lazy per-language dictionary cache (loaded on demand from /i18n/<lang>.json)
  const LOADED_DICTS = new Map();
  const PENDING_DICTS = new Map();

  function _compileTplPairs(tplPairs) {
    const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return (tplPairs || []).map((pair) => {
      const zhTpl = pair[0];
      const targetTpl = pair[1];
      const parts = zhTpl.split("${X}");
      let pattern = "^";
      for (let i = 0; i < parts.length; i++) {
        pattern += escRe(parts[i]);
        if (i < parts.length - 1) {
          const isTrailing = i === parts.length - 2 && parts[parts.length - 1] === "";
          pattern += isTrailing ? "([\\s\\S]+)" : "([\\s\\S]+?)";
        }
      }
      pattern += "$";
      return { re: new RegExp(pattern), targetTpl };
    });
  }

  function registerLangDict(lang, payload) {
    if (!lang || !payload || typeof payload !== "object") return null;
    const staticMap = new Map(Object.entries(payload.static || {}));
    const compiledTpls = _compileTplPairs(payload.tpl || []);
    const dict = { staticMap, compiledTpls };
    LOADED_DICTS.set(lang, dict);
    return dict;
  }

  function loadLangDict(lang) {
    if (!lang || lang === "zh-CN" || !SUPPORTED_CODES.has(lang)) {
      return Promise.resolve(null);
    }
    if (LOADED_DICTS.has(lang)) {
      return Promise.resolve(LOADED_DICTS.get(lang));
    }
    if (PENDING_DICTS.has(lang)) {
      return PENDING_DICTS.get(lang);
    }
    const req = (async () => {
      try {
        const res = await fetch(`/i18n/${encodeURIComponent(lang)}.json`, { cache: "no-store" });
        if (!res || !res.ok) return null;
        const data = await res.json();
        return registerLangDict(lang, data);
      } catch (_) {
        return null;
      } finally {
        PENDING_DICTS.delete(lang);
      }
    })();
    PENDING_DICTS.set(lang, req);
    return req;
  }

  // Dynamic regex patterns with full 12-language native formatters
  const PATTERNS = window.__MOLTSKIN_I18N_PATTERNS || [];

  const ZH_CHAR_RE = /[\u4e00-\u9fff]/;
  const REGION_ZH_RE = /^[\u4e00-\u9fff·\s]+\(([A-Z]{2})\)$/;
  const origText = new WeakMap();
  const origAttrs = new WeakMap();
  // "label" is translated on <optgroup> only (the group heading of a select).
  const ATTRS = ["placeholder", "title", "aria-label", "label"];

  let currentLang = "zh-CN";
  // Pages served into profile windows carry the panel language, since their localStorage is the profile's own.
  const pageLang = document.documentElement.getAttribute("data-ui-lang");
  if (pageLang && SUPPORTED_CODES.has(pageLang)) {
    currentLang = pageLang;
  } else {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved && SUPPORTED_CODES.has(saved)) currentLang = saved;
    } catch (_) {}
  }
  function syncDir() {
    const dir = RTL_LANGS.has(currentLang) ? "rtl" : "ltr";
    if (document.documentElement.getAttribute("dir") !== dir) {
      document.documentElement.setAttribute("dir", dir);
    }
    if (document.body && document.body.getAttribute("dir") !== dir) {
      document.body.setAttribute("dir", dir);
    }
  }
  syncDir();

  function formatRegionCode(cc, lang) {
    try {
      const locMap = {
        "zh-CN": "zh-CN", "zh-TW": "zh-TW", en: "en", ja: "ja", ko: "ko",
        ru: "ru", pt: "pt", vi: "vi", de: "de", es: "es", fr: "fr", tr: "tr", id: "id", fa: "fa", ar: "ar",
        th: "th", uk: "uk", hi: "hi", pl: "pl", it: "it",
      };
      const loc = locMap[lang] || "en";
      const name = new Intl.DisplayNames([loc], { type: "region" }).of(cc);
      return name && name !== cc ? `${name} (${cc})` : cc;
    } catch (_) {
      return cc;
    }
  }

  function translateText(src, lang, depth = 0) {
    if (!src || lang === "zh-CN" || depth > 3) return src;
    const trimmed = src.trim();
    if (!trimmed) return src;

    const dict = LOADED_DICTS.get(lang);
    if (dict) {
      const hit = dict.staticMap.get(trimmed);
      if (hit) {
        return src.replace(trimmed, hit);
      }
    }

    const regMatch = trimmed.match(REGION_ZH_RE);
    if (regMatch) {
      return src.replace(trimmed, formatRegionCode(regMatch[1], lang));
    }

    for (let i = 0; i < PATTERNS.length; i++) {
      const p = PATTERNS[i];
      const m = trimmed.match(p.re);
      if (m) {
        const fn = p[lang] || p.en;
        if (fn) return src.replace(trimmed, fn(...m));
      }
    }

    if (ZH_CHAR_RE.test(trimmed)) {
      const compiledTpls = dict ? dict.compiledTpls : [];
      for (let i = 0; i < compiledTpls.length; i++) {
        const ct = compiledTpls[i];
        const m = trimmed.match(ct.re);
        if (m) {
          const targetTpl = ct.targetTpl;
          const rendered = targetTpl.replace(/\$\{(\d+)\}/g, (_, k) => {
            const idx = Number(k);
            const val = m[idx] != null ? m[idx] : "";
            return ZH_CHAR_RE.test(val) ? translateText(val, lang, depth + 1) : val;
          });
          return src.replace(trimmed, rendered);
        }
      }
      const seqMatch = trimmed.match(/^#(\d+)\s+(.+)$/);
      if (seqMatch) {
        const inner = translateText(seqMatch[2], lang, depth + 1);
        if (inner !== seqMatch[2]) return src.replace(trimmed, `#${seqMatch[1]} ${inner}`);
      }
      if (trimmed.includes(" · ")) {
        const parts = trimmed.split(" · ");
        const mapped = parts.map((pt) => translateText(pt, lang, depth + 1));
        if (mapped.some((v, idx) => v !== parts[idx])) {
          return src.replace(trimmed, mapped.join(" · "));
        }
      }
    }
    return src;
  }

  function pageUnitForLang(lang) {
    if (lang === "zh-CN") return "页";
    if (lang === "zh-TW") return "頁";
    if (lang === "ja") return "ページ";
    if (lang === "ko") return "페이지";
    return "";
  }

  function isSkippedNode(el, forAttr = false) {
    if (!el || el.nodeType !== 1) return false;
    const tag = el.tagName;
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "PRE" || tag === "SVG") {
      return true;
    }
    if (el.hasAttribute("data-no-i18n")) {
      return true;
    }
    if (!forAttr && el.getAttribute("translate") === "no") {
      return true;
    }
    if (el.classList && (
      el.classList.contains("agent-msg-text") ||
      el.classList.contains("chat-msg-body") ||
      el.classList.contains("profile-name-cell") ||
      el.classList.contains("mono-val")
    )) {
      return true;
    }
    return false;
  }

  function applyToTree(root) {
    if (!root) return;
    const lang = currentLang;

    // 1. Text nodes
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        let p = node.parentElement;
        let insideCode = false;
        while (p && p !== root.parentElement) {
          if (p.tagName === "TEXTAREA" || isSkippedNode(p, false)) return NodeFilter.FILTER_REJECT;
          if (p.tagName === "CODE") insideCode = true;
          p = p.parentElement;
        }
        if (insideCode) {
          const entry = origText.get(node);
          const checkStr = entry ? entry.base : node.nodeValue;
          if (!ZH_CHAR_RE.test(checkStr)) return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    let node;
    while ((node = walker.nextNode())) {
      const cur = node.nodeValue;
      let entry = origText.get(node);
      if (!entry || (cur !== entry.last && cur !== entry.base)) {
        entry = { base: cur, last: cur };
        origText.set(node, entry);
      }
      const base = entry.base;
      const trimmedBase = base.trim();
      let next;
      if (lang === "zh-CN") {
        next = base;
      } else if (trimmedBase === "页") {
        const unit = pageUnitForLang(lang);
        next = unit ? base.replace("页", unit) : "";
      } else {
        next = translateText(base, lang);
      }
      entry.last = next;
      if (cur !== next) {
        node.nodeValue = next;
      }
    }

    // 2. Attributes (placeholder, title, aria-label, optgroup label)
    const els = root.querySelectorAll ? root.querySelectorAll("[placeholder],[title],[aria-label],optgroup[label]") : [];
    for (let i = 0; i < els.length; i++) {
      const el = els[i];
      if (isSkippedNode(el, true)) continue;
      let saved = origAttrs.get(el);
      if (!saved) {
        saved = {};
        origAttrs.set(el, saved);
      }
      for (let j = 0; j < ATTRS.length; j++) {
        const attr = ATTRS[j];
        if (!el.hasAttribute(attr) || (attr === "label" && el.tagName !== "OPTGROUP")) continue;
        const curVal = el.getAttribute(attr);
        let entry = saved[attr];
        if (!entry || (curVal !== entry.last && curVal !== entry.base)) {
          entry = { base: curVal, last: curVal };
          saved[attr] = entry;
        }
        const nextVal = lang === "zh-CN" ? entry.base : translateText(entry.base, lang);
        entry.last = nextVal;
        if (curVal !== nextVal) {
          el.setAttribute(attr, nextVal);
        }
      }
    }
  }

  let isApplying = false;
  let applyScheduled = false;
  function scheduleApply() {
    if (applyScheduled) return;
    applyScheduled = true;
    queueMicrotask(() => {
      applyScheduled = false;
      applyAll();
    });
  }

  function syncSelectors() {
    const selects = document.querySelectorAll(".ui-lang-select");
    for (let i = 0; i < selects.length; i++) {
      if (selects[i].value !== currentLang) {
        selects[i].value = currentLang;
      }
    }
  }

  let origDocTitle = "";
  function applyAll() {
    if (isApplying) return;
    isApplying = true;
    try {
      document.documentElement.lang = currentLang;
      syncDir();
      if (!origDocTitle && document.title) origDocTitle = document.title;
      if (origDocTitle) {
        document.title = currentLang === "zh-CN" ? origDocTitle : translateText(origDocTitle, currentLang);
      }
      if (document.body) {
        applyToTree(document.body);
      }
      syncSelectors();
    } finally {
      isApplying = false;
    }
  }

  function setLang(lang) {
    if (!SUPPORTED_CODES.has(lang)) return;
    currentLang = lang;
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch (_) {}
    if (lang !== "zh-CN" && !LOADED_DICTS.has(lang)) {
      loadLangDict(lang).then(() => {
        if (currentLang === lang) {
          applyAll();
          window.dispatchEvent(new CustomEvent("moltskin:langchange", { detail: { lang } }));
        }
      });
    }
    applyAll();
    window.dispatchEvent(new CustomEvent("moltskin:langchange", { detail: { lang } }));
  }


  function init() {
    if (currentLang !== "zh-CN" && !LOADED_DICTS.has(currentLang)) {
      loadLangDict(currentLang).then(() => {
        applyAll();
        window.dispatchEvent(new CustomEvent("moltskin:langchange", { detail: { lang: currentLang } }));
      });
    }
    applyAll();
    document.addEventListener("change", (ev) => {
      const t = ev.target;
      if (t && t.classList && t.classList.contains("ui-lang-select")) {
        setLang(t.value);
      }
    });

    if (typeof MutationObserver !== "undefined" && document.body) {
      const obs = new MutationObserver(() => {
        if (isApplying || currentLang === "zh-CN") return;
        scheduleApply();
      });
      obs.observe(document.body, {
        childList: true,
        subtree: true,
        characterData: true,
        attributes: true,
        attributeFilter: ATTRS,
      });
    }
  }

  window.MoltskinI18n = {
    LANGUAGES: SUPPORTED,
    getLang: () => currentLang,
    isRtl: (langOverride) => RTL_LANGS.has(langOverride || currentLang),
    setLang,
    loadLang: loadLangDict,
    _registerDict: registerLangDict,
    t: (text, langOverride) => translateText(text, langOverride || currentLang),
    apply: applyAll,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
