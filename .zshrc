#!/usr/bin/env zsh
###############################################################################
# $HOME/.zshrc — rubbermetal's zsh configuration
#
# The zsh twin of .bashrc: same sections, same order, same behavior wherever
# zsh allows. Change a setting here and in .bashrc together.
#
# Shared config (aliases, functions, env, PATH, colors) lives in:
#   $HOME/.config/bash.d/shell_common.sh
#
# This file handles zsh-specific settings: history, zle, setopt,
# completions, and prompt, plus the things only zsh can do (marked
# "zsh extra": shared history, Up-arrow search, Tab menu, suggestions,
# syntax colors).
###############################################################################

# Per-machine paths. Not tracked. Applies before the interactive return.
[ -f "$HOME/.config/dotfiles-machine.sh" ] && . "$HOME/.config/dotfiles-machine.sh"

# Exit if not interactive
[[ -o interactive ]] || return

# Keep PATH free of duplicates.
typeset -U path

###############################################################################
# 1. Load shared config (env, PATH, aliases, functions)
###############################################################################

COMMON_SH="$HOME/.config/bash.d/shell_common.sh"
if [[ -f "$COMMON_SH" ]]; then
    emulate sh -c "source $COMMON_SH"
else
    echo "Warning: shell_common.sh not found at $COMMON_SH" >&2
fi

###############################################################################
# 2. Global zsh definitions
###############################################################################

# zsh reads /etc/zshrc on its own before this file.

###############################################################################
# 3. History (same sizes and rules as bash; zsh keeps its own file because
#    the two shells write history differently)
###############################################################################

HISTFILE="${DATA_DIR:-$HOME/.config/bash.d/data}/history_zsh"
[[ ! -f "$HISTFILE" ]] && touch "$HISTFILE" 2>/dev/null

HISTSIZE=5000000
SAVEHIST=2000000
setopt INC_APPEND_HISTORY       # bash: PROMPT_COMMAND='history -a'
setopt SHARE_HISTORY            # zsh extra: open terminals see each other's history
setopt HIST_IGNORE_SPACE        # bash: ignoreboth
setopt HIST_IGNORE_ALL_DUPS     # bash: erasedups
HISTORY_IGNORE='(ls|l|ll|la|cd|exit|clear|history)'   # bash: HISTIGNORE
export HSTR_CONFIG=hicolor

###############################################################################
# 4. Shell options (zsh names for the bash shopt list)
###############################################################################

# checkwinsize, cmdhist, expand_aliases, sourcepath, checkhash, globstar:
# zsh does these by default. dirspell/cdspell have no silent zsh version.
setopt APPEND_HISTORY           # histappend
setopt HIST_VERIFY              # histverify
setopt EXTENDED_GLOB            # extglob
setopt AUTO_CD                  # autocd
setopt CDABLE_VARS              # cdable_vars
setopt NO_CASE_GLOB             # nocaseglob
setopt GLOB_DOTS                # dotglob
setopt INTERACTIVE_COMMENTS     # bash allows # comments at the prompt
setopt NO_BEEP

###############################################################################
# 5. Key bindings (zsh names for the bash readline bindings)
###############################################################################

bindkey -e
# History search is fzf's Ctrl+R (section 9), same as bash.
bindkey ' ' magic-space                         # Space:magic-space

# Home and End, whichever code the terminal sends.
bindkey '^[[1~' beginning-of-line
bindkey '^[[4~' end-of-line
bindkey '^[[7~' beginning-of-line
bindkey '^[[8~' end-of-line
bindkey '^[[H'  beginning-of-line
bindkey '^[[F'  end-of-line
bindkey '^[[3~' delete-char

# zsh extra: Up/Down search history for what is already typed.
bindkey '^[[A' up-line-or-search
bindkey '^[[B' down-line-or-search

###############################################################################
# 6. Completions
###############################################################################

# System completions. The dump goes in ~/.cache, not the home folder.
fpath=("$HOME/.local/share/zsh/site-functions" $fpath)
autoload -Uz compinit
command mkdir -p "$HOME/.cache/zsh"
# compinit renames its cache with mv: use the plain mv, not the dotfiles one.
if (( $+functions[mv] )); then
    functions -c mv _dotfiles_mv && unfunction mv
    compinit -d "$HOME/.cache/zsh/zcompdump"
    functions -c _dotfiles_mv mv && unfunction _dotfiles_mv
else
    compinit -d "$HOME/.cache/zsh/zcompdump"
fi

zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}'   # completion-ignore-case
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"     # colored-stats
unsetopt LIST_AMBIGUOUS                                     # show-all-if-ambiguous

# zsh extras: arrow-key menu on Tab, group headings, complete mid-word.
zmodload zsh/complist
zstyle ':completion:*' menu select
zstyle ':completion:*:descriptions' format '%B%d%b'
setopt COMPLETE_IN_WORD

# FZF completions and key bindings
if [[ -f /usr/share/fzf/completion.zsh ]]; then
    source /usr/share/fzf/completion.zsh
fi
if [[ -f /usr/share/fzf/key-bindings.zsh ]]; then
    source /usr/share/fzf/key-bindings.zsh
fi

# Custom completions: the same commands as bash.d/completions.
compdef '_files -g "*.(img|iso|raw|gz|xz|zip)"' clone
compdef '_files -g "*.(tar|tar.gz|tar.bz2|tar.xz|tgz|tbz2|gz|bz2|zip|rar|7z|z)"' extract
compdef _directories fzcd
compdef _directories mkcd
compdef _nothing shell_health shell_profile
_dotfiles_calc_words() { compadd sqrt sin cos tan log pi e }
compdef _dotfiles_calc_words calc

###############################################################################
# 7. Command-not-found hook
###############################################################################

if [[ -r /usr/share/doc/pkgfile/command-not-found.zsh ]]; then
    source /usr/share/doc/pkgfile/command-not-found.zsh
elif [[ -r /etc/zsh_command_not_found ]]; then
    source /etc/zsh_command_not_found
fi

###############################################################################
# 8. Powerline
###############################################################################

if command -v powerline-daemon &>/dev/null; then
    powerline-daemon -q
    if [[ -f /usr/share/powerline/bindings/zsh/powerline.zsh ]]; then
        source /usr/share/powerline/bindings/zsh/powerline.zsh
    fi
fi

###############################################################################
# 9. FZF (zsh init)
###############################################################################

if [[ -f "$HOME/.fzf.zsh" ]]; then
    source "$HOME/.fzf.zsh"
elif command -v fzf &>/dev/null; then
    source <(fzf --zsh)
fi

###############################################################################
# 10. Zoxide (zsh init)
###############################################################################

command -v zoxide &>/dev/null && eval "$(zoxide init zsh)"

###############################################################################
# 11. Fun facts
###############################################################################

if [[ -f "${CONFIG_BASH_DIR:-$HOME/.config/bash.d}/functions/fun-facts.sh" ]]; then
    fun-facts 2>/dev/null
fi

###############################################################################
# 12. Prompt. Console box, else Oh My Posh, else Starship, else plain.
###############################################################################

[ -f "$HOME/.config/shell/prompt.sh" ] && . "$HOME/.config/shell/prompt.sh"

###############################################################################
# 13. 256-color nano syntax (X terminals). The console keeps nanorc.
###############################################################################

[ -f "$HOME/.config/nano/enable-x.sh" ] && . "$HOME/.config/nano/enable-x.sh"

###############################################################################
# 14. Zsh extras: grey suggestions from history (Right arrow accepts) and
#     command-line syntax colors. Loaded last so they wrap every widget.
###############################################################################

ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=black,bold'
for _zplug in zsh-autosuggestions zsh-syntax-highlighting; do
    for _zdir in "$HOME/.local/share/zsh" /usr/share/zsh/plugins /usr/share; do
        if [[ -f "$_zdir/$_zplug/$_zplug.zsh" ]]; then
            source "$_zdir/$_zplug/$_zplug.zsh"
            break
        fi
    done
done
unset _zplug _zdir

if (( ${+ZSH_HIGHLIGHT_STYLES} )); then
    ZSH_HIGHLIGHT_HIGHLIGHTERS=(main)
    ZSH_HIGHLIGHT_STYLES[command]='fg=green,bold'
    ZSH_HIGHLIGHT_STYLES[alias]='fg=green,bold'
    ZSH_HIGHLIGHT_STYLES[builtin]='fg=cyan,bold'
    ZSH_HIGHLIGHT_STYLES[function]='fg=cyan,bold'
    ZSH_HIGHLIGHT_STYLES[path]='fg=cyan'
    ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=yellow'
    ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=yellow'
    ZSH_HIGHLIGHT_STYLES[globbing]='fg=magenta,bold'
    ZSH_HIGHLIGHT_STYLES[comment]='fg=black,bold'
fi

###############################################################################
# 15. Local overrides (per-machine, not tracked in git)
###############################################################################

[[ -f "$HOME/.zshrc.local" ]] && source "$HOME/.zshrc.local"
