#!/usr/bin/env bash
# Guarda o banco na branch "dados", separada do código.
#
#   dados.sh recuperar   traz o banco salvo na última execução
#   dados.sh salvar      grava o banco, se ele mudou
#
# A branch tem sempre um único commit, substituído a cada mudança. Assim o
# repositório não cresce todo dia.
set -euo pipefail

BANCO=dados/macrobrief.db

# Código 2 do ls-remote = a branch não existe. Qualquer outro erro interrompe,
# para uma falha de rede não ser confundida com a primeira execução.
existe_branch() {
  local codigo=0
  git ls-remote --exit-code --heads origin refs/heads/dados >/dev/null || codigo=$?
  case $codigo in
    0) return 0 ;;
    2) return 1 ;;
    *) echo "Não foi possível consultar a branch dados" >&2; exit "$codigo" ;;
  esac
}

case "${1:-}" in
  recuperar)
    if existe_branch; then
      git fetch --quiet --depth=1 origin refs/heads/dados
      git show FETCH_HEAD:macrobrief.db >"$BANCO"
      echo "Dados recuperados."
    else
      echo "Primeira execução: ainda não há dados salvos."
    fi
    ;;
  salvar)
    arquivo=$(git hash-object -w "$BANCO")
    pasta=$(printf '100644 blob %s\tmacrobrief.db\n' "$arquivo" | git mktree)
    if existe_branch; then
      git fetch --quiet --depth=1 origin refs/heads/dados
      if [ "$pasta" = "$(git rev-parse 'FETCH_HEAD^{tree}')" ]; then
        echo "Nenhum dado novo."
        exit 0
      fi
    fi
    export GIT_AUTHOR_NAME="github-actions[bot]" GIT_COMMITTER_NAME="github-actions[bot]"
    export GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"
    export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
    commit=$(git commit-tree "$pasta" -m "dados: atualização de $(TZ=America/Sao_Paulo date +%d/%m/%Y)")
    git push --quiet --force origin "$commit:refs/heads/dados"
    echo "Dados salvos."
    ;;
  *)
    echo "Uso: dados.sh recuperar | salvar" >&2
    exit 1
    ;;
esac
