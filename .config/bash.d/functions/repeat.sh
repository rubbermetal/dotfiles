###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# repeat: Run a command n times.
#
# Usage, in bash and zsh:
#   repeat 3 echo hello
#   repeat 3 eval 'date; sleep 1'     several commands
#
# zsh has this built in as a word of its language, so nothing is defined there.
# The bash version below is in quotes (eval) because zsh cannot even read a
# function with that name.
###############################################################################
if [ -n "${BASH_VERSION-}" ]; then
    eval 'repeat() {
        if ! [[ "${1:-}" =~ ^[0-9]+$ ]] || (( 10#$1 == 0 || $# < 2 )); then
            echo "Usage: repeat <n> <command>"
            return 1
        fi
        local _repeat_n=$((10#$1)) _repeat_cmd="$2"
        shift 2
        # The first word goes through eval, so aliases work; the others stay as they are, also with spaces.
        (( $# > 0 )) && _repeat_cmd+="$(printf " %q" "$@")"
        while (( _repeat_n-- > 0 )); do
            eval "$_repeat_cmd"
        done
    }'
fi
