###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# addpath: Add a directory to PATH, or remove it. The order of the others stays.
#
# Usage:
#   addpath <dir>                    add at the end
#   addpath <dir> first              add at the beginning
#   addpath <dir> remove             take it out
#   addpath <dir> first verbose      also say what was done
#
# For another variable set AP_VAR_NAME (and AP_VAR_DELIM when it is not ':'):
#   AP_VAR_NAME=MANPATH; addpath ~/man
#
# A directory that is already there is not added again; one that does not exist
# is not added. Works in bash and zsh.
# Returns: 0 done or already there, 1 no such directory or wrong use.
###############################################################################
addpath() {
    local entry="${1:-}" position="${2:-}" verbose="${3:-}"
    local var="${AP_VAR_NAME:-PATH}" delim="${AP_VAR_DELIM:-:}"
    local old="" rest="" item="" new="" count=0 found=0
    unset AP_VAR_NAME

    case "$entry" in
        ""|-h|--help)
            echo "Usage: addpath <dir> [first|remove] [verbose]"
            return 1 ;;
        *"$delim"*)
            echo "Error: a directory with '$delim' in its name cannot be in $var." >&2
            return 1 ;;
    esac
    if ! [[ "$var" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "Error: '$var' is not a variable name." >&2
        return 1
    fi

    [[ "$entry" == "/" ]] || entry="${entry%/}"
    if [[ "$position" != "remove" && ! -d "$entry" ]]; then
        [[ -n "$verbose" ]] && echo "-- Error: $entry does not exist or is not a directory."
        return 1
    fi

    # Copy the list without the entry, in the same order.
    eval "old=\"\${$var-}\""
    [[ -n "$old" ]] && rest="$old$delim"
    while [[ -n "$rest" ]]; do
        item="${rest%%"$delim"*}"
        rest="${rest#*"$delim"}"
        if [[ "$item" == "$entry" || "$item" == "$entry/" ]]; then
            found=1
            continue
        fi
        [[ "$count" -gt 0 ]] && new="$new$delim"
        new="$new$item"
        count=$((count + 1))
    done

    if [[ "$position" == "remove" ]]; then
        [[ -n "$verbose" && "$found" -eq 1 ]] && echo "-- Removed $entry from $var"
        [[ -n "$verbose" && "$found" -eq 0 ]] && echo "-- $entry is not in $var."
    elif [[ "$found" -eq 1 ]]; then
        [[ -n "$verbose" ]] && echo "-- $entry is already in $var. Not re-adding."
        return 0
    elif [[ "$count" -eq 0 ]]; then
        new="$entry"
    elif [[ "$position" == "first" ]]; then
        new="$entry$delim$new"
    else
        new="$new$delim$entry"
    fi
    [[ -n "$verbose" && "$position" != "remove" ]] && echo "-- Added $entry to the ${position:-end} of $var"

    eval "$var=\"\$new\""
    export "$var"
}
