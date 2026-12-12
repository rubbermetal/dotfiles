vim9script

const fzf = 'fzf --layout=reverse --info=inline --border=none --color=dark,bg:-1,bg+:#16303a,fg:#c5d4d9,fg+:#ffffff,hl:#ffa62b,hl+:#ffc56b,prompt:#2fd6c3,pointer:#ffa62b,info:#5f7f88,gutter:-1 '

# Command that shows a file in the fzf preview pane
def Preview(): string
  if executable('bat')
    return 'bat --color=always --style=numbers '
  endif
  return 'cat '
enddef

# Open a chosen file
def OpenFile(file: string)
  execute 'edit ' .. fnameescape(file)
enddef

# Switch to a chosen buffer; the line starts with its number
def OpenBuffer(line: string)
  execute 'buffer ' .. str2nr(line)
enddef

# Close the popup and hand the chosen line to Chosen
def Finish(win: number, buf: number, outfile: string, Chosen: func(string))
  popup_close(win)
  if bufexists(buf)
    execute 'bwipeout! ' .. buf
  endif
  var lines: list<string> = filereadable(outfile) ? readfile(outfile) : []
  delete(outfile)
  if len(lines) > 0 && lines[0] != ''
    Chosen(lines[0])
  endif
enddef

# Run fzf in a terminal popup and pass the chosen line to Chosen.
# close_cb, not exit_cb: closing the popup before Vim has left the terminal makes it swallow the next key.
# The timer is needed because files can not be opened safely inside the callback.
def Run(title: string, command: string, Chosen: func(string))
  if !executable('fzf')
    echohl ErrorMsg
    echo 'fzf is not installed'
    echohl None
    return
  endif
  const outfile = tempname()
  var win = 0
  var buf = 0
  buf = term_start(['/bin/sh', '-c', command .. ' > ' .. shellescape(outfile)],
    {hidden: 1, close_cb: (_) => timer_start(0, (_) => Finish(win, buf, outfile, Chosen))})
  setbufvar(buf, '&buflisted', 0)
  win = popup_create(buf, {
    title: ' ' .. title .. ' ',
    minwidth: &columns * 8 / 10,
    maxwidth: &columns * 8 / 10,
    minheight: &lines * 8 / 10,
    maxheight: &lines * 8 / 10,
    pos: 'center',
    border: [],
    borderchars: ['─', '│', '─', '│', '╭', '╮', '╯', '╰'],
    zindex: 200})
enddef

# Pick a file with fzf and open it
export def Files()
  Run('Files', fzf .. '--keep-right --walker=file,hidden --walker-skip=.git,node_modules,__pycache__,.venv,venv --preview=' .. shellescape(Preview() .. '{}'),
    OpenFile)
enddef

# Pick a word from the project with fzf and open it
export def Words()
  var search = 'grep -rnI --exclude-dir=.git -e . .'
  if system('git rev-parse --is-inside-work-tree 2>/dev/null') =~ 'true'
    search = 'git grep -nI --untracked -e .'
  endif
  var preview = 'cat {1}'
  if executable('bat')
    preview = 'bat --color=always --style=numbers --highlight-line {2} {1}'
  endif
  var cmd = search .. ' | ' .. fzf .. '--delimiter=: --nth=3.. --preview=' .. shellescape(preview) .. ' --preview-window=down,50%,+{2}-/2'
  Run('Words', cmd, (line) => {
    var m = matchlist(line, '^\(.\{-}\):\(\d\+\):')
    if empty(m)
      return
    endif
    execute 'edit ' .. fnameescape(m[1])
    cursor(str2nr(m[2]), 1)
    normal! zz
  })
enddef

# Pick a listed buffer with fzf and open it
export def Buffers()
  var lines: list<string> = []
  for b in getbufinfo({buflisted: 1})
    var name: string = get(b, 'name', '')
    if !empty(name)
      add(lines, b.bufnr .. "\t" .. fnamemodify(name, ':~:.'))
    endif
  endfor
  const tmp = tempname()
  writefile(lines, tmp)
  Run('Buffers', fzf .. "--delimiter='\\t' --with-nth=2.. < " .. shellescape(tmp),
    OpenBuffer)
enddef

# Pick a recently used file with fzf and open it
export def Recent()
  var lines: list<string> = []
  for f in v:oldfiles
    var path: string = f[0] ==# '~' ? fnamemodify(f, ':p') : f
    if filereadable(path)
      add(lines, path)
    endif
  endfor
  const tmp = tempname()
  writefile(lines, tmp)
  Run('Recent', fzf .. '--keep-right --preview=' .. shellescape(Preview() .. '{}') .. ' < ' .. shellescape(tmp),
    OpenFile)
enddef
