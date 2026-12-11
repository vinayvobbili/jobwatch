"""The Claude directory's "Commands or web addresses in the plugin's text" rule, as a check on the built copy.

The rule bans install steps, download and shell commands, package manager names, $VARIABLES, names of settings or
credentials files, and web addresses (bare domains and email addresses too) from every file. Addresses may stay in the
top-level README, changelog and license and in the manifest's link fields, as long as no other text names those fields.
It also flags hook names, agent files, command-line options, character codes, text that looks like an address in code,
and links that aren't a plain [text](target). It matches words, so this does too. v0.15.1 was refused for it.
"""

import json
import re

COMMANDS = {
    "an install or download step": r"(?i)\b(?:re)?(?:un)?(?:install|download)\w*",
    "a package manager": r"(?i)\b(?:npm|npx|pnpm|yarn|bunx?|pip3?|pipx|uvx?|brew|pypi|conda|winget|apt-get)\b",
    "a shell command": r"`jobwatch [^`]*`|(?i:command[- ]line)|\b(?:curl|wget|sudo|chmod)\b|\bgit clone\b|```",
    "a command-line option": r"(?<![\w-])--[a-z][\w-]*",
    "a variable": r"\$\{?[A-Za-z_]",
    "a settings or credentials file": r"~/|(?<![\w/])\.(?:env|mcp)\b|[\w-]+\.(?:json|ya?ml|toml|ini|cfg|conf)\b",
    "a hook or agent file": r"\b(?:SessionStart|PreToolUse|PostToolUse|UserPromptSubmit|CLAUDE\.md|AGENTS\.md)\b",
    "a character code": r"&#?\w+;",
    "an address in code": r"\b(?:window|document)\.\w+",
    "a link that isn't plain": r"\]\([^)\n]*\s[^)\n]*\)",
}
ADDRESSES = {
    "a web address": r"(?i)\bhttps?://|\bwww\.|\b[a-z0-9-]+\.(?:com|org|net|io|ai|dev|app|co|fyi|sh)\b",
    "an email address": r"[\w.+-]+@[\w-]+\.\w+",
    "a link field's name": r"(?i)\b(?:url|homepage)\b",
}
ADDRESSES_ALLOWED = {"README.md", "CHANGELOG.md", "LICENSE"}  # at the plugin's top level only
LINK_FIELDS = re.compile(r"^(?:homepage|repository|url|\w+Url)$")
MANIFEST = ".claude-plugin/plugin.json"


def _without_links(value):
    """The manifest without its link fields, where an address is allowed."""
    if isinstance(value, dict):
        return {k: _without_links(v) for k, v in value.items() if not LINK_FIELDS.match(k)}
    return [_without_links(v) for v in value] if isinstance(value, list) else value


def findings(name: str, text: str) -> list[str]:
    """What the rule objects to in one text file; `name` is its path inside the plugin, with forward slashes."""
    rules = dict(COMMANDS)
    if name == MANIFEST:
        try:
            text = json.dumps(_without_links(json.loads(text)), indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            pass  # not JSON: every line of it is text
    if name not in ADDRESSES_ALLOWED:
        rules |= ADDRESSES
    found = []
    for what, pattern in rules.items():
        if match := re.search(pattern, text):
            line = text.count("\n", 0, match.start()) + 1
            found.append(f"{name} ({what}: {match.group()!r} on line {line})")
    return found
