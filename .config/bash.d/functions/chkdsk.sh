###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# chkdsk: Check the health of the attached disks (SMART, kernel log, read-only).
#
# Only reads, never repairs. Asks for the sudo password when SMART is read.
#
# Usage:
#   chkdsk                    every attached disk
#   chkdsk sda /dev/sdd       only these
#   chkdsk --json             JSON instead of text
#   chkdsk --no-smart         without SMART, no sudo needed
#   chkdsk --help             all options
#
# Returns: 0 healthy, 1 warning, 2 unhealthy, 3 usage error.
#
# The program is $HOME/.local/share/chkdsk/chkdsk. SMART needs smartmontools.
###############################################################################
chkdsk() {
    local script="$HOME/.local/share/chkdsk/chkdsk" arg

    if [[ ! -f "$script" ]]; then
        echo "Error: chkdsk script not found at $script. Run the dotfiles install.sh." >&2
        return 127
    fi

    for arg in "$@"; do
        case "$arg" in
            -h|--help|-s|--no-smart) bash "$script" "$@"; return ;;
        esac
    done

    if [[ "$(id -u)" -eq 0 ]]; then
        bash "$script" "$@"
    else
        command sudo bash "$script" "$@"
    fi
}
