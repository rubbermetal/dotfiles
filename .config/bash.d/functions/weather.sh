###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# weather: Show the weather now and the forecast for today, from wttr.in.
#
# Usage:
#   weather Chicago
#   weather New York
#   weather 60601            zip code
#   weather ORD              airport
#
# Needs curl. Returns: 0 shown, 1 no location or no answer.
###############################################################################
weather() {
    local place="$*" options="1&n&F&u"   # today, narrow, no advertising, US units

    if [[ -z "$place" ]]; then
        echo "Usage: weather <location>   (city, zip code or airport)"
        return 1
    fi
    if [[ "$place" == *[?\&#%/]* ]]; then
        echo "Error: '$place' is not a location." >&2
        return 1
    fi
    if ! command -v curl &>/dev/null; then
        echo "Error: 'curl' is required for this function." >&2
        return 1
    fi

    [[ -t 1 ]] || options="$options&T"   # no colors in a file or a pipe
    place="$(printf '%s' "$place" | tr ' ' '+')"

    if ! command curl -fsS -m 20 "https://wttr.in/$place?$options" 2>/dev/null; then
        echo "Error: no weather for '$*'. Wrong location, no internet, or wttr.in is down." >&2
        return 1
    fi
}
