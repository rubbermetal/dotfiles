###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# say: Speak text aloud with Google text-to-speech.
#
# The text is sent to Google, so do not use it for anything private.
#
# Usage:
#   say "Hello, world"
#   echo "Hello" | say
#
# Needs gtts-cli (on PATH or in ~/venv/bin) and mpv or mpg123.
# Returns: 0 spoken, 1 nothing to say, a missing program or a failure.
###############################################################################
say() {
    local gtts_cmd="gtts-cli" player="" text="" temp_file="" result=0

    if ! command -v "$gtts_cmd" &>/dev/null; then
        gtts_cmd="$HOME/venv/bin/gtts-cli"
    fi
    if ! command -v "$gtts_cmd" &>/dev/null; then
        echo "Error: gtts-cli not found. Install it with: uv tool install gTTS" >&2
        return 1
    fi

    if command -v mpv &>/dev/null; then
        player="mpv"
    elif command -v mpg123 &>/dev/null; then
        player="mpg123"
    else
        echo "Error: no audio player found, install mpv or mpg123." >&2
        return 1
    fi

    if [[ "$#" -gt 0 ]]; then
        text="$*"
    elif [[ ! -t 0 ]]; then
        text="$(cat)"
    fi
    if [[ -z "$text" ]]; then
        echo "Usage: say 'hello world' or echo 'hi' | say" >&2
        return 1
    fi

    temp_file="$(mktemp --suffix=.mp3)" || return 1

    if ! "$gtts_cmd" -l en -o "$temp_file" -- "$text"; then
        echo "Error: could not make the speech (no internet?)." >&2
        result=1
    elif [[ "$player" == "mpv" ]]; then
        mpv --no-video "$temp_file" &>/dev/null </dev/null || result=1
    else
        mpg123 -q "$temp_file" </dev/null || result=1
    fi

    command rm -f "$temp_file"
    return "$result"
}
