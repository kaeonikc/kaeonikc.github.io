#compdef kb
# Tab completion for `kb` (zsh), with a hint beside every choice.
# Load it from ~/.zshrc, after compinit:   source "<site>/tools/kb/kb.zsh"
# The choices come from `kb` itself (Typer's fish-format output: "value<TAB>hint" per line),
# so this file never needs regenerating when commands, topics or notes change.

_kb() {
  local -a lines plain open
  local line value hint
  lines=("${(@f)$(_KB_COMPLETE=complete_fish _TYPER_COMPLETE_FISH_ACTION=get-args \
                  _TYPER_COMPLETE_ARGS="${words[1,$CURRENT]}" command kb 2>/dev/null)}")
  lines=(${lines:#})                      # drop empty lines
  if (( ! ${#lines} )); then              # nothing to choose from: files, or say what to type
    case ${words[CURRENT-1]} in
      --from|-f)  _files ;;
      --title|-t) compadd -x 'title' ;;
      --slug)     compadd -x 'slug: lower-case-with-hyphens (becomes the URL)' ;;
      --port|-p)  compadd -x 'port number (default 1313)' ;;
      --key|-k)   compadd -x 'citation key (default: author+year)' ;;
      --release)  compadd -x 'GitHub release name (default: files)' ;;
      *) case ${words[2]} in
           attach) _files ;;
           cite)   compadd -x 'DOI (10.xxxx/...) or arXiv id (arXiv:2210.05363)' ;;
           new)    compadd -x '<topic>/<slug> or blog/<slug>' ;;
           *)      compadd -x 'no suggestions' ;;
         esac ;;
    esac
    return
  fi
  for line in $lines; do
    value=${line%%$'\t'*}
    hint=${line#*$'\t'}
    [[ $hint == $line ]] && hint=
    if [[ $value == */ ]]; then           # topic/ : no space after, the slug follows
      open+=("${value//:/\\:}${hint:+:$hint}")
    else
      plain+=("${value//:/\\:}${hint:+:$hint}")
    fi
  done
  (( ${#plain} )) && _describe -t values 'kb' plain
  (( ${#open} )) && _describe -t topics 'topic' open -S ''
  return 0
}

compdef _kb kb
