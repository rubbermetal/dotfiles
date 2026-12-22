# .config/bash.d/functions/ai-vault.sh
#
# Unlock the password vault before starting the claude, grok or gemini CLI.
#
# Usage:
#   claude
#   grok
#   gemini -p "hi"     (any arguments pass straight through)
#
# `command claude` (or `command grok`, `command gemini`) skips the check.

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

_vault_ready() {
    if command -v vault >/dev/null 2>&1 && [ -t 0 ]; then
        vault status >/dev/null 2>&1
        local _vault_rc=$?
        if [ "$_vault_rc" -eq 3 ]; then
            vault unlock || {
                echo "$1: vault is still locked; \"command $1\" starts $1 without it" >&2
                return 1
            }
        fi
    fi
    return 0
}

claude() { _vault_ready claude || return 1; command claude "$@"; }
grok()   { _vault_ready grok || return 1; command grok "$@"; }
gemini() { _vault_ready gemini || return 1; command gemini "$@"; }
