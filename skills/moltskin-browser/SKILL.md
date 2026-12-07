---
name: moltskin-browser
description: Drive isolated Moltskin Chromium browsers (multi-profile cookies, per-profile proxies, open-source Chromium 159/158/156 kernels) from Claude Code, Codex, Antigravity, or Cursor using token-efficient heredoc batch scripts and @N snapshot refs — without conflicting with Moltskin's built-in AI Agent.
---

# Moltskin Browser (`moltskin-browser`)

Use `moltskin-browser` whenever a task needs **isolated browser profiles**, **separate cookies/logins**, **per-profile proxies**, or **specific Chromium kernel versions (159 / 158 / 156)** while keeping Moltskin's built-in AI Agent and your other tabs untouched.

## Quick Check & Built-In 14-Platform CLI (`site`)

For 14 platforms (**YouTube, X, TikTok, Instagram, LinkedIn, Bilibili, Douyin, Xiaohongshu, Amazon, Reddit, GitHub, Hacker News, Threads, Facebook** — 211 vertical creator/content/search commands; run `site list` to browse them all), prefer `moltskin-browser site` first — it uses sub-second direct APIs where available or fast isolated-world extraction on Moltskin profiles, saving ~90% tokens compared to multi-turn raw DOM snapshots. Add `--format table` or `--format md` for human-readable output:

```bash
# List all 14 built-in platform CLIs (211 actions) + detected host official CLIs (e.g. douyin-open-cli, gh)
moltskin-browser site list --format md

# Creator profile (followers + recent works) & content intelligence
moltskin-browser site youtube channel "@JeffSu" --limit 5 --format table
moltskin-browser site youtube search "AI agent" --limit 5
moltskin-browser site youtube transcript "https://www.youtube.com/watch?v=FwOTs4UxQS4"
moltskin-browser site youtube comments "https://www.youtube.com/watch?v=FwOTs4UxQS4" --limit 8
moltskin-browser site bilibili hot --limit 8 --format table
moltskin-browser site bilibili user 946974 --format table
moltskin-browser site bilibili video BV1xx411c7mD
moltskin-browser site douyin hot --limit 8
moltskin-browser site douyin profile "https://www.douyin.com/user/..."
moltskin-browser site ig profile "@instagram" --limit 6
moltskin-browser site linkedin jobs "AI Engineer" --limit 8
moltskin-browser site amazon search "usb c hub" --limit 8
moltskin-browser site amazon product B09B8V1LZ3
moltskin-browser site x search "moltskin" --limit 8
moltskin-browser site x profile "@elonmusk" --limit 5
moltskin-browser site x thread "https://x.com/user/status/123456"
moltskin-browser site tiktok profile "@tiktok" --limit 6 --format table
moltskin-browser site tiktok video "https://www.tiktok.com/@tiktok/video/..."
moltskin-browser site xhs user "https://www.xiaohongshu.com/user/profile/..."
moltskin-browser site xhs search "效率工具" --limit 8
moltskin-browser site xhs note "https://www.xiaohongshu.com/explore/..."
moltskin-browser site github repo yushui2022/Moltskin-Browser
moltskin-browser site hn top --limit 10 --format table
```

```bash
moltskin-browser status
```

## Recommended Batch Workflow (1 Heredoc = Multiple Steps)

Batch navigation, inspection, and interactions into a single `moltskin-browser run` heredoc instead of one shell call per click:

```bash
moltskin-browser run --profile "research-us" <<'EOF'
open_or_reuse_tab("https://example.com")
log(snapshot_text())
EOF
```

Then act on the `@1`, `@2` refs returned by `snapshot_text()`:

```bash
moltskin-browser run --profile "research-us" <<'EOF'
open_or_reuse_tab("https://example.com")
snapshot_text()
click("@1")
fill("@2", "moltskin")
press("Enter")
wait_for(text="Results", timeout=15)
log(snapshot_text())
EOF
```

## Multi-Profile, Proxy & Kernel Options

```bash
# Auto-create and launch an isolated profile on Chromium 158 with a dedicated proxy
moltskin-browser run --profile "shop-eu" --kernel "158.0.8127.88" --proxy "socks5://user:pass@host:1080" <<'EOF'
open_or_reuse_tab("https://httpbin.org/ip")
log(snapshot_text())
EOF
```

Or switch between multiple isolated profiles inside one script:

```bash
moltskin-browser run <<'EOF'
log(list_profiles())
use_profile("account-a", kernel="159.0.8154.59")
open_or_reuse_tab("https://example.com")
log(snapshot_text(include_text=False))
EOF
```

## Core Rules

1. **Batch steps in one heredoc** — combine `open_or_reuse_tab`, `snapshot_text`, `click`, `fill`, `wait_for`, and `js` in one invocation to save tokens and round-trips.
2. **Use `open_or_reuse_tab(url)`** — idempotently reuses an existing tab for that URL/origin instead of opening duplicate tabs on retries.
3. **Prefer `@N` or `loc=` locators** — `@1` (from latest `snapshot_text()`), `loc=text:Sign in`, `loc=role:button:Submit`, `loc=href:/pricing`, `loc=css:...`, or raw CSS. Transient DOM errors auto-retry; permanent errors fail fast.
4. **Stealth-first defaults** — `snapshot_text()` and `js()` run in an **isolated world** (`isolated=True`) by default, and sequential interactions (`click`/`fill`/`press`/`scroll`) automatically include humanized motion + randomized inter-action pacing (`0.25–0.72s`) so batching saves LLM tokens without producing robotic 0ms bursts. Only pass `--fast` for local dev/QA.
5. **Human handoff for 2FA / login / CAPTCHA** — call `wait_for_human("请完成 2FA 验证", url_contains="/dashboard", timeout=180)` to send a desktop notification and auto-resume as soon as the user finishes in the visible Moltskin window.
6. **Zero conflict with built-in Moltskin Agent** — `moltskin-browser` only talks to profile/page endpoints (`/api/v1/profiles/...`) on the profile you specify. Never stop or modify profiles you did not select unless the user asks.
7. **Visual inspection** — call `screenshot("/tmp/page.png")` when layout/visual state matters (returns a saved PNG path instead of dumping base64 into context).
8. **Full API on demand** — run `moltskin-browser help` (or call `help()` inside a script) for all helper signatures.
