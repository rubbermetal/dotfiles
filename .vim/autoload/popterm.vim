vim9script
highlight default link PopTerm Terminal

var buf = 0
var win = 0

# Toggle the terminal popup: close it when open, otherwise show or start the shell.
export def Toggle(): void
  if win != 0 && !empty(popup_getpos(win))
    popup_close(win)
    win = 0
    return
  endif
  # Vim allows one terminal popup at a time; leave the fzf finder alone when it is open.
  if &buftype == 'terminal' && win_gettype() == 'popup'
    return
  endif
  if buf == 0 || !bufexists(buf) || term_getstatus(buf) !~ 'running'
    buf = term_start(&shell, {hidden: 1, term_finish: 'close', term_kill: 'hup', term_highlight: 'PopTerm'})
    setbufvar(buf, '&buflisted', 0)
  endif
  var width = &columns * 8 / 10
  var height = &lines * 8 / 10
  win = popup_create(buf, {
    title: ' Terminal ',
    pos: 'center',
    minwidth: width,
    maxwidth: width,
    minheight: height,
    maxheight: height,
    border: [],
    borderchars: ['─', '│', '─', '│', '╭', '╮', '╯', '╰'],
    zindex: 200,
  })
enddef
