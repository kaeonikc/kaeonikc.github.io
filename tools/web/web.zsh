#compdef web
# Tab completion for `web` (zsh), with a hint beside every choice.
# Load it from ~/.zshrc, after compinit:   source "<site>/tools/web/web.zsh"
# The choices come from `web` itself (Typer's fish-format output: "value<TAB>hint" per line),
# so this file never needs regenerating when commands, topics or notes change.

_web() {
  local -a lines plain open
  local line value hint
  lines=("${(@f)$(_WEB_COMPLETE=complete_fish _TYPER_COMPLETE_FISH_ACTION=get-args \
                  _TYPER_COMPLETE_ARGS="${words[1,$CURRENT]}" command web 2>/dev/null)}")
  lines=(${lines:#})                      # drop empty lines
  if [[ ${words[2]} == cv ]] && (( CURRENT > 2 )) && (( $+commands[cv] )); then   # web cv …: the cv tool's own hints
    lines=("${(@f)$(_CV_COMPLETE=complete_fish _TYPER_COMPLETE_FISH_ACTION=get-args \
                    _TYPER_COMPLETE_ARGS="cv ${words[3,$CURRENT]}" command cv 2>/dev/null)}")
    lines=(${lines:#})
  fi
  # `web 1<Tab>`, `web t<Tab>`: IDs (pages, topics, chats, ideas, vault notes)
  if (( CURRENT == 2 )) && [[ $PREFIX == ([0-9]|[tipvs][0-9])* ]]; then
    local -a idl
    idl=("${(@f)$(_WEB_COMPLETE=complete_fish _TYPER_COMPLETE_FISH_ACTION=get-args \
                  _TYPER_COMPLETE_ARGS="web open $PREFIX" command web 2>/dev/null)}")
    idl=(${idl:#})
    local -a ids
    for line in $idl; do
      value=${line%%$'\t'*}; hint=${line#*$'\t'}; [[ $hint == $line ]] && hint=
      ids+=("${value//:/\\:}${hint:+:$hint}")
    done
    (( ${#ids} )) && _describe -V -t ids 'ID (web <ID> opens it)' ids
    return 0
  fi
  if (( ! ${#lines} )); then              # nothing to choose from: files, or say what to type
    case ${words[CURRENT-1]} in
      --from|-f)  _files ;;
      --title|-t) compadd -x 'title (quote it if it has spaces)' ;;
      --slug)     compadd -x 'slug: lower-case-with-hyphens (becomes the URL)' ;;
      --port|-p)  compadd -x 'port number (default 1313)' ;;
      --key|-k)   compadd -x 'citation key (default: author+year)' ;;
      --release)  compadd -x 'GitHub release name (default: files)' ;;
      --name|-n)  compadd -x 'page slug to add the link to' ;;
      *) case ${words[2]} in
           attach) _files ;;
           cite)   compadd -x 'DOI (10.xxxx/...) or arXiv id (arXiv:2210.05363)' ;;
           new)    compadd -x '<topic>/<slug> or blog/<slug>' ;;
           add)    compadd -x '"idea text" in quotes, then -T <topic>' ;;
           grab)   compadd -x 'share link (AI Mode / Gemini), or just Enter for the copied chat' ;;
           import) compadd -x 'no vault notes found (check vault = … in ~/.config/web/config.toml)' ;;
           expand) compadd -x 'no unwritten ideas (add one: web add "idea" -T <topic>)' ;;
           rename) compadd -x 'new name: lower-case-with-hyphens' ;;
           topic)  if [[ ${words[3]} == new ]]; then compadd -x 'topic folder: lower-case-with-hyphens, e.g. cosmology'
                   else compadd -x 'no suggestions'; fi ;;
           *)      compadd -x 'no suggestions' ;;
         esac ;;
    esac
    return
  fi
  # `web <Tab>`: show the commands in groups
  if (( CURRENT == 2 )) && [[ ${words[2]} != -* ]]; then
    local -A group=(help workspace tui workspace open workspace cd workspace
      site site cv site map site serve site
      topic structure add structure outline structure expand structure mv structure rename structure arrange structure
      grab content import content polish content translate content new content edit content cite content attach content
      list publish check publish publish publish hide publish show publish push publish ids publish doctor publish)
    local -a g_workspace g_site g_structure g_content g_publish g_other
    for line in $lines; do
      value=${line%%$'\t'*}; hint=${line#*$'\t'}; [[ $hint == $line ]] && hint=
      case ${group[$value]:-other} in
        workspace) g_workspace+=("$value:$hint") ;;
        site)      g_site+=("$value:$hint") ;;
        structure) g_structure+=("$value:$hint") ;;
        content)   g_content+=("$value:$hint") ;;
        publish)   g_publish+=("$value:$hint") ;;
        *)         g_other+=("$value:$hint") ;;
      esac
    done
    zstyle ':completion:*:*:web:*' group-name ''
    zstyle -t ':completion:*:*:web:*:descriptions' format || \
      zstyle ':completion:*:*:web:*:descriptions' format '%F{blue}── %d ──%f'
    zstyle ':completion:*:*:web:*' list-grouped yes
    (( ${#g_workspace} )) && _describe -t workspace 'workspace (web alone opens it)' g_workspace
    (( ${#g_site} ))      && _describe -t site 'site: whole website, menu, CV' g_site
    (( ${#g_structure} )) && _describe -t structure 'structure: topics, outlines, map' g_structure
    (( ${#g_content} ))   && _describe -t content 'content: capture and write' g_content
    (( ${#g_publish} ))   && _describe -t publish 'list, check, publish' g_publish
    (( ${#g_other} ))     && _describe -t other 'other' g_other
    return 0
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
  if [[ ${words[2]} == (import|expand) ]]; then   # keep web's order (ready notes first, outline order)
    (( ${#plain} )) && _describe -V -t values 'web' plain
  else
    (( ${#plain} )) && _describe -t values 'web' plain
  fi
  (( ${#open} )) && _describe -t topics 'topic' open -S ''
  return 0
}

# `web cd <ID>` must change this shell's directory, which a program cannot do: wrap it.
web() {
  if [[ $1 == cd && $# -ge 2 && $2 != -* ]]; then
    local d
    d=$(command web cd --print "${@:2}") || return
    [[ -n $d && -d $d ]] && builtin cd -- "$d" && print -P "%F{8}→ $d%f"
  else
    command web "$@"
  fi
}

compdef _web web
