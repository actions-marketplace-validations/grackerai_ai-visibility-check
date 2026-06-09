# GrackerAI AI Visibility Check

[![Marketplace](https://img.shields.io/badge/GitHub%20Marketplace-AI%20Visibility%20Check-purple?logo=github)](https://github.com/marketplace/actions/grackerai-ai-visibility-check)
[![Test](https://github.com/grackerai/ai-visibility-check/actions/workflows/test.yml/badge.svg)](https://github.com/grackerai/ai-visibility-check/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A GitHub Action that catches the ways a site quietly goes invisible to AI search engines — blocked AI crawlers, a missing or malformed `llms.txt`, and pages without the structured data that ChatGPT, Perplexity, Claude, and Gemini lean on to extract and cite content.

Built and maintained by [GrackerAI](https://gracker.ai) — the GEO/AEO platform that helps B2B SaaS and cybersecurity brands get cited inside AI-generated answers.

## Why this exists

A site can rank fine on Google and still be unquotable by AI engines. The usual culprits live in config and templates, not application logic: a `Disallow: /` that swept up `GPTBot` and `ClaudeBot`, an `llms.txt` that never shipped, a content refactor that dropped the JSON-LD. None of it fails a normal test suite. This Action makes AI visibility a check that runs on every push.

For the bigger picture on getting cited by AI engines, see the [GrackerAI blog](https://gracker.ai/blog) and [why GEO matters](https://gracker.ai/why-gracker-ai).

## Usage

```yaml
- name: AI visibility check
  uses: grackerai/ai-visibility-check@v1
  with:
    robots: public/robots.txt
    llms-txt: public/llms.txt
    pages: dist/index.html, dist/pricing.html
```

Every input is optional — supply what applies. Paths resolve from the repo checkout; values starting with `http(s)://` are fetched live.

## Inputs

| Input | Default | Description |
|---|---|---|
| `robots` | `''` | Path or URL to `robots.txt`. |
| `llms-txt` | `''` | Path or URL to `llms.txt`. |
| `pages` | `''` | HTML files or URLs to check for JSON-LD (comma/space separated). |
| `crawlers` | *(built-in list)* | Override the AI crawler user-agents to check. |
| `fail-on` | `warning` | Minimum severity that fails the build: `error`, `warning`, or `never`. |

## Outputs

| Output | Description |
|---|---|
| `result` | `pass` or `fail`. |
| `errors` | Number of errors found. |
| `warnings` | Number of warnings found. |

## What gets checked

**robots.txt** — reports whether the major AI crawlers are allowed or blocked at the site root. The built-in list covers GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, anthropic-ai, PerplexityBot, Perplexity-User, Google-Extended, Applebot-Extended, CCBot, Bytespider, meta-externalagent, and Amazonbot.

**llms.txt** — validates the [llmstxt.org](https://llmstxt.org) structure: a single H1 title, a recommended blockquote summary, and `##` sections of well-formed markdown links for AI engines to follow.

**Pages** — extracts and parses every `application/ld+json` block, reports the schema types present, and warns when a page has no structured data or none of the commonly-cited types (`Article`, `FAQPage`, `Organization`, and friends).

## Visibility is more than not being blocked

This Action keeps you crawlable. [GrackerAI](https://gracker.ai) makes you the answer — daily monitoring of how often ChatGPT, Perplexity, Claude, and Gemini cite you versus competitors, plus content built to earn those citations. [Get a free AI visibility analysis](https://gracker.ai).

## License

[MIT](LICENSE) © GrackerAI
