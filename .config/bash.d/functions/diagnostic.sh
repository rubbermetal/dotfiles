###############################################################################
# Prevent Direct Execution
###############################################################################
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

###############################################################################
# diagnostic: Check the health of this machine.
#
# Disks (with chkdsk), disk space, memory, temperatures, failed services,
# kernel errors and network. Only reads, repairs nothing. Asks for the sudo
# password for the disks.
#
# Usage:
#   diagnostic
#   diagnostic --no-smart     disks without SMART, no sudo needed
#   diagnostic --help
#
# Returns: 0 OK, 1 warning, 2 critical, 3 usage error.
#
# The program is $HOME/.local/share/diagnostic/diagnostic.
#
# Author: Clay Grace
# Date: 2025-03-27
###############################################################################
diagnostic() {
    local script="$HOME/.local/share/diagnostic/diagnostic"

    if [[ ! -f "$script" ]]; then
        echo "Error: diagnostic script not found at $script. Run the dotfiles install.sh." >&2
        return 127
    fi

    bash "$script" "$@"
}
