#!/usr/bin/env python3
"""GrackerAI AI Visibility Check.

Catches the ways a site accidentally becomes invisible to AI search engines:
blocked AI crawlers, a missing or malformed llms.txt, and pages without the
structured data those engines lean on to extract and cite content.

Maintained by GrackerAI — https://gracker.ai
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

# The AI crawlers that matter most for AEO/GEO visibility.
DEFAULT_AI_CRAWLERS = [
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "anthropic-ai",
    "PerplexityBot",
    "Perplexity-User",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
    "Bytespider",
    "meta-externalagent",
    "Amazonbot",
]

RECOMMENDED_SCHEMA = {"Organization", "Article", "BlogPosting", "FAQPage", "BreadcrumbList", "WebSite", "Product"}
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
LDJSON_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

SEVERITY_ORDER = {"never": 3, "error": 2, "warning": 1, "notice": 0}


class Findings:
    def __init__(self):
        self.items = []

    def error(self, source, message):
        self.items.append(("error", source, message))

    def warning(self, source, message):
        self.items.append(("warning", source, message))

    def notice(self, source, message):
        self.items.append(("notice", source, message))

    def count(self, level):
        return sum(1 for lvl, _, _ in self.items if lvl == level)

    def emit_annotations(self):
        for level, source, message in self.items:
            print(f"::{level} file={source}::{message.replace(chr(10), ' ')}")


def is_url(value):
    return value.startswith("http://") or value.startswith("https://")


def load_text(value):
    if is_url(value):
        req = urllib.request.Request(value, headers={"User-Agent": "grackerai-ai-visibility-check"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", errors="replace")
    with open(value, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


# ---------------------------------------------------------------------------
# robots.txt — AI crawler access
# ---------------------------------------------------------------------------


def parse_robots(text):
    """Return {user_agent_lower: {"disallow": [...], "allow": [...]}}."""
    groups = {}
    current_agents = []
    expecting_agents = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            if not expecting_agents:
                current_agents = []
            current_agents.append(value.lower())
            groups.setdefault(value.lower(), {"disallow": [], "allow": []})
            expecting_agents = True
        elif field in ("disallow", "allow"):
            expecting_agents = False
            for agent in current_agents:
                groups[agent][field].append(value)
    return groups


def crawler_blocked(groups, crawler):
    """Return (addressed, blocked) for a crawler against parsed robots groups."""
    token = crawler.lower()
    group = groups.get(token)
    addressed = group is not None
    if group is None:
        group = groups.get("*")
    if group is None:
        return addressed, False  # nothing applies -> allowed
    blocked = "/" in group["disallow"] and "/" not in group["allow"]
    return addressed, blocked


def validate_robots(value, crawlers, findings):
    try:
        text = load_text(value)
    except (OSError, urllib.error.URLError) as exc:
        findings.error(value, f"Could not read robots.txt: {exc}")
        return
    groups = parse_robots(text)
    blocked_any = False
    for crawler in crawlers:
        addressed, blocked = crawler_blocked(groups, crawler)
        if blocked:
            blocked_any = True
            findings.warning(value, f"AI crawler '{crawler}' is blocked from the site root.")
        elif addressed:
            findings.notice(value, f"AI crawler '{crawler}' is explicitly addressed and allowed.")
    if not blocked_any:
        findings.notice(value, "No checked AI crawler is blocked at the site root.")


# ---------------------------------------------------------------------------
# llms.txt
# ---------------------------------------------------------------------------


def validate_llms_txt(value, findings):
    try:
        text = load_text(value)
    except (OSError, urllib.error.URLError) as exc:
        findings.error(value, f"Could not read llms.txt: {exc}")
        return

    lines = text.splitlines()
    stripped = [ln for ln in lines if ln.strip()]
    if not stripped:
        findings.error(value, "llms.txt is empty.")
        return

    # Spec: the file must start with a single H1 project title.
    if not stripped[0].startswith("# "):
        findings.error(value, "llms.txt must begin with an H1 title line ('# Name').")

    if sum(1 for ln in lines if ln.startswith("# ")) > 1:
        findings.warning(value, "llms.txt has more than one H1; the spec expects exactly one.")

    # A blockquote summary right after the title is recommended.
    after_title = stripped[1] if len(stripped) > 1 else ""
    if not after_title.startswith(">"):
        findings.warning(value, "No blockquote summary after the title (recommended by the spec).")

    sections = [ln for ln in lines if ln.startswith("## ")]
    links = MD_LINK_RE.findall(text)
    if not sections and not links:
        findings.warning(value, "llms.txt has no '##' sections or links; it gives AI engines little to follow.")

    for _, url in links:
        u = url.strip()
        if not (u.startswith("http://") or u.startswith("https://") or u.startswith("/")):
            findings.warning(value, f"Link target does not look like a URL: {u}")


# ---------------------------------------------------------------------------
# JSON-LD structured data
# ---------------------------------------------------------------------------


def collect_types(node, found):
    if isinstance(node, dict):
        t = node.get("@type")
        if isinstance(t, str):
            found.add(t)
        elif isinstance(t, list):
            found.update(x for x in t if isinstance(x, str))
        for v in node.values():
            collect_types(v, found)
    elif isinstance(node, list):
        for item in node:
            collect_types(item, found)


def validate_page(value, findings):
    try:
        html = load_text(value)
    except (OSError, urllib.error.URLError) as exc:
        findings.error(value, f"Could not read page: {exc}")
        return
    blocks = LDJSON_RE.findall(html)
    if not blocks:
        findings.warning(value, "No JSON-LD structured data found; AI engines have less to extract and cite.")
        return
    found = set()
    for i, block in enumerate(blocks):
        try:
            data = json.loads(block)
        except json.JSONDecodeError as exc:
            findings.error(value, f"JSON-LD block #{i + 1} is invalid JSON: {exc}")
            continue
        collect_types(data, found)
    if found:
        findings.notice(value, f"JSON-LD types present: {', '.join(sorted(found))}.")
        if not (found & RECOMMENDED_SCHEMA):
            findings.warning(value, "No commonly-cited schema types (Article, FAQPage, Organization, ...) found.")


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def write_summary(findings):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    icons = {"error": "🔴", "warning": "🟡", "notice": "🔵"}
    lines = ["## GrackerAI AI Visibility Check", ""]
    if not findings.items:
        lines.append("✅ No issues found.")
    else:
        lines.append("| | Source | Finding |")
        lines.append("|---|---|---|")
        for level, source, message in findings.items:
            lines.append(f"| {icons.get(level, '')} | `{source}` | {message.replace('|', chr(92) + '|')} |")
    lines += [
        "",
        "_Checked by the [GrackerAI AI Visibility Check]"
        "(https://github.com/marketplace/actions/grackerai-ai-visibility-check). "
        "Track and grow your visibility across ChatGPT, Perplexity, Claude, and Gemini with "
        "[GrackerAI](https://gracker.ai)._",
    ]
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def write_outputs(result, errors, warnings):
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"result={result}\nerrors={errors}\nwarnings={warnings}\n")


def split_list(value):
    return [x.strip() for x in re.split(r"[,\s]+", value) if x.strip()]


def main():
    parser = argparse.ArgumentParser(description="Check a site's visibility to AI search engines.")
    parser.add_argument("--robots", default="")
    parser.add_argument("--llms-txt", default="")
    parser.add_argument("--pages", default="")
    parser.add_argument("--crawlers", default="")
    parser.add_argument("--fail-on", default="warning", choices=["error", "warning", "never"])
    args = parser.parse_args()

    robots = args.robots.strip()
    llms = args.llms_txt.strip()
    pages = split_list(args.pages)
    crawlers = split_list(args.crawlers) or DEFAULT_AI_CRAWLERS

    if not any([robots, llms, pages]):
        print("::error::Provide at least one of 'robots', 'llms-txt', or 'pages'.")
        sys.exit(1)

    findings = Findings()
    if robots:
        validate_robots(robots, crawlers, findings)
    if llms:
        validate_llms_txt(llms, findings)
    for page in pages:
        validate_page(page, findings)

    findings.emit_annotations()
    write_summary(findings)

    errors = findings.count("error")
    warnings = findings.count("warning")
    threshold = SEVERITY_ORDER[args.fail_on]
    should_fail = False
    if args.fail_on != "never":
        if threshold <= SEVERITY_ORDER["error"] and errors > 0:
            should_fail = True
        if threshold <= SEVERITY_ORDER["warning"] and warnings > 0:
            should_fail = True

    result = "fail" if should_fail else "pass"
    write_outputs(result, errors, warnings)
    print(f"\nGrackerAI AI Visibility Check: {errors} error(s), {warnings} warning(s) — {result.upper()}")
    sys.exit(1 if should_fail else 0)


if __name__ == "__main__":
    main()
