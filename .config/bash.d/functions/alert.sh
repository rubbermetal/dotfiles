###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

# alert: desktop notification when a long command ends.
#   sleep 10; alert
# A function, not an alias: the missing-program check splits alias bodies at
# | & ; and misread the sed pattern below as a command.
alert() {
    _alert_status=$?
    notify-send --urgency=low -i "$([ "$_alert_status" = 0 ] && echo terminal || echo error)" \
        "$(history | tail -n1 | sed -e 's/^\s*[0-9]\+\s*//;s/[;&|]\s*alert$//')"
}
