vim9script

# Default colours, so the popup also works without a theme.
highlight default link HintKey Special
highlight default link HintGroup Directory

# Show a which-key style popup for tree and run the Ex command of the chosen key.
export def Show(title: string, tree: dict<any>): void
  var levels: list<any> = [[title, tree]]
  var value = ''
  while true
    var level = levels[-1]
    var curTitle: string = level[0]
    var curTree: dict<any> = level[1]
    var ks: list<string> = sort(keys(curTree))
    var labels: list<string> = []
    var width = 0
    for k in ks
      var entry = curTree[k]
      var label: string = entry[0]
      if type(entry[1]) == v:t_dict
        label = '+' .. label
      endif
      add(labels, label)
      if strdisplaywidth(label) > width
        width = strdisplaywidth(label)
      endif
    endfor
    var lines: list<string> = []
    for idx in range(len(ks))
      var pad = repeat(' ', width - strdisplaywidth(labels[idx]))
      add(lines, '  ' .. ks[idx] .. '  →  ' .. labels[idx] .. pad .. '  ')
    endfor
    var opts = {
      'title': ' ' .. curTitle .. ' ',
      'pos': 'botright',
      'line': &lines - 2,
      'col': &columns,
      'border': [],
      'borderchars': ['─', '│', '─', '│', '╭', '╮', '╯', '╰'],
      'zindex': 300,
    }
    var winid = popup_create(lines, opts)
    matchadd('HintKey', '^  \zs\S', 10, -1, {'window': winid})
    matchadd('HintGroup', '+.*', 10, -1, {'window': winid})
    redraw
    var key = ''
    try
      key = getcharstr()
    catch /^Vim:Interrupt$/
      key = "\<Esc>"
    endtry
    popup_close(winid)
    if has_key(curTree, key)
      var val = curTree[key][1]
      if type(val) == v:t_string
        value = val
        break
      endif
      if type(val) == v:t_dict
        add(levels, [curTree[key][0], val])
        continue
      endif
    endif
    if key == "\<Esc>"
      return
    endif
    if key == "\<BS>"
      if len(levels) > 1
        remove(levels, -1)
        continue
      endif
      return
    endif
    return
  endwhile
  if !empty(value)
    feedkeys("\<Cmd>" .. value .. "\<CR>", 'in')
  endif
enddef
