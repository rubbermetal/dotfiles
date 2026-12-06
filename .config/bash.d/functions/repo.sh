###############################################################################
# repo OWNER/NAME — clone with ghq if needed, then cd into the repo
#
# Example:
#   repo rubbermetal/dotfiles    # -> ~/src/github.com/rubbermetal/dotfiles
###############################################################################

repo() {
    if [ $# -ne 1 ]; then
        echo 'usage: repo <owner>/<name>' >&2
        return 2
    fi
    local dest
    dest=$(ghq get -p "$1") || return
    cd "$dest" || return
}
