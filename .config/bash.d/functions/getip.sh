###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# getip: Show the external (WAN) IP address.
#
# Usage:
#   getip
#
# Asks the next website when one does not answer. Needs curl or wget.
# Returns: 0 address shown, 1 no address.
###############################################################################
getip() {
    local url ip

    if ! command -v curl &>/dev/null && ! command -v wget &>/dev/null; then
        echo "Error: 'curl' or 'wget' required for this function." >&2
        return 1
    fi

    for url in https://ifconfig.me https://icanhazip.com https://api.ipify.org; do
        if command -v curl &>/dev/null; then
            ip="$(command curl -fsS -m 5 "$url" 2>/dev/null)"
        else
            ip="$(command wget -qO- -T 5 -t 1 "$url" 2>/dev/null)"
        fi
        # Only an address counts, not the text of an error page.
        if [[ "$ip" =~ ^[0-9a-fA-F.:]+$ ]]; then
            echo "$ip"
            return 0
        fi
    done

    echo "Error: could not get the address (no internet?)." >&2
    return 1
}
