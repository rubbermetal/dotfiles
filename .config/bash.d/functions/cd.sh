###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# Enhanced 'cd' Function with Fuzzy Jumping Fallback via 'z'
#
# This function behaves like the standard 'cd' but adds:
#   - Defaults to the home directory when no arguments are provided.
#   - Finds folders under ~/src and the project folder from anywhere (CDPATH).
#   - Supports multiple arguments for fuzzy directory jumping via 'z'
#     when the target directory is not found.
#   - Graceful fallback if 'z' is not installed.
#   - If zoxide has not seen the folder yet, finds it on disk by name: first in
#     the home folder, then everywhere else. One match: goes there. Several: pick
#     one with fzf. zoxide learns the folder, so next time it is instant.
#
# Examples:  cd backgrounds     cd nginx     cd rubbermetal/st-patched
#   - Upon each successful directory change, it appends the new path to a 
#     cd-history file in the $DATA_DIR directory unique to this terminal,
#     avoiding duplicate entries if the current directory is already logged.
#
# Note: This function is intended for interactive shell sessions.
###############################################################################
# _cd_rank ROOT: sort folder paths (stdin): visible before hidden, then nearest first.
# With exactly one visible folder, only that one is printed: it is the obvious choice.
_cd_rank() {
    awk -v root="$1" '{
        rel = substr($0, length(root) + 1); h[NR] = (rel ~ /\/\./); vis += !h[NR]
        line[NR] = h[NR] "\t" gsub("/", "/", rel) "\t" $0
    } END { for (i = 1; i <= NR; i++) if (vis != 1 || !h[i]) print line[i] }' | sort -k1,1n -k2,2n | cut -f3-
}

# _cd_search NAME: print the folder called NAME (or ending in a/b); asks with fzf when there are several.
_cd_search() {
    local root="${CD_SEARCH_ROOT:-/}" typed="$1" pat found
    pat="$(printf '%s' "${1%/}" | sed 's/[][*?\\]/\\&/g')"
    # Match the last name first and the whole path only when one was typed; with LC_ALL=C that is
    # several times faster than matching every path.
    case "$pat" in
        */*) set -- -iname "${pat##*/}" -ipath "*/$pat" ;;
        *)   set -- -iname "$pat" ;;
    esac
    found="$(LC_ALL=C find "$HOME" \( -name .git -o -name .cache -o -name node_modules -o -name __pycache__ \) -prune \
        -o -type d "$@" -print 2>/dev/null | _cd_rank "$HOME")"
    if [ -z "$found" ]; then
        found="$(LC_ALL=C find "${root%/}/" -maxdepth 8 \( -path "$HOME" -o -path /proc -o -path /sys -o -path /dev -o -path /run \
            -o -path /tmp -o -path /.snapshots -o -path /var/lib/docker -o -name .git -o -name node_modules \) -prune \
            -o -type d "$@" -print 2>/dev/null | _cd_rank "${root%/}")"
    fi
    if [ -z "$found" ]; then
        echo "cd: no folder named '$typed' found" >&2
        return 1
    fi
    if [ "$(printf '%s\n' "$found" | wc -l)" -gt 1 ] && command -v fzf >/dev/null 2>&1; then
        printf '%s\n' "$found" | fzf --height=40% --layout=reverse --prompt="cd $typed > "
    else
        printf '%s\n' "$found" | head -n 1
    fi
}

cd() {
    local ret=0 search="" target=""
    local cd_history_file="$DATA_DIR/cd-history-$$"

    # If not in an interactive shell, use builtin cd directly.
    if [[ $- != *i* ]]; then
        builtin cd "$@"
        ret=$?
    elif [[ "$#" -eq 0 ]]; then
        builtin cd ~
        ret=$?
    elif [[ "$1" == "-" || "$1" == -* ]]; then
        builtin cd "$@"
        ret=$?
    elif [[ -d "$1" ]]; then
        builtin cd "$@"
        ret=$?
    elif builtin cd "$@" >/dev/null 2>&1; then
        # Found through CDPATH (set in shell_common.sh), e.g. a project under ~/src.
        ret=0
    else
        # .zshrc loads this file in sh mode, where arrays start at 0; zoxide
        # needs zsh's own mode or it warns about its setup for no reason.
        [[ -n "${ZSH_VERSION:-}" ]] && emulate -L zsh
        # Several words or a fixed path (/x, ./x, ../x) are not a name to search for.
        if [[ "$#" -eq 1 && "$1" != /* && "$1" != ./* && "$1" != ../* ]]; then
            search=1
        fi
        if command -v z >/dev/null 2>&1; then
            if [[ -n "$search" ]]; then z "$@" 2>/dev/null; else z "$@"; fi
            ret=$?
        else
            ret=1
        fi
        # zoxide has not seen it: find it on disk. Going there makes zoxide learn it.
        if [[ $ret -ne 0 && -n "$search" ]]; then
            target="$(_cd_search "$1")" && builtin cd -- "$target"
            ret=$?
        fi
    fi

    if [[ $ret -eq 0 ]]; then
        local current_dir
        current_dir=$(pwd)
        # Append only if the last history entry is not the same as current_dir.
        if [[ ! -f "$cd_history_file" || "$(tail -n 1 "$cd_history_file")" != "$current_dir" ]]; then
            echo "$current_dir" >> "$cd_history_file"
        fi
        echo "Directory changed to $current_dir (recorded in cd history: $cd_history_file)."
    else
        echo "cd: failed to change directory." >&2
    fi

    return $ret
}

