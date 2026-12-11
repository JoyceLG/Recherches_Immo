#!/bin/sh
# Vérification d'une installation (NAS ou PC). À lancer depuis le dossier du projet, celui qui
# contient compose.yaml et .env :
#   sudo sh verifier-installation.sh
# Le script ne modifie rien, hormis un fichier témoin créé puis supprimé dans backups/.

set -u
OK=0
KO=0
pass() { OK=$((OK + 1)); printf '  [OK]    %s\n' "$1"; }
fail() { KO=$((KO + 1)); printf '  [ÉCHEC] %s\n' "$1"; }
info() { printf '  [info]  %s\n' "$1"; }
title() { printf '\n== %s ==\n' "$1"; }

if docker compose version >/dev/null 2>&1; then
    DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    DC="docker-compose"
else
    echo "docker compose introuvable (lancez le script avec sudo sur le NAS)." >&2
    exit 2
fi
[ -f .env ] || { echo "Fichier .env introuvable : lancez le script depuis le dossier du projet." >&2; exit 2; }

env_value() { sed -n "s/^$1=//p" .env | tail -n 1 | tr -d '"\r'; }
WEB_PORT=$(env_value WEB_PORT); WEB_PORT=${WEB_PORT:-8000}
PUBLIC_URL=$(env_value PUBLIC_URL)

title "Conteneurs"
for svc in db web worker; do
    id=$($DC ps -q "$svc" 2>/dev/null)
    if [ -z "$id" ]; then fail "$svc : absent"; continue; fi
    state=$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$id")
    case "$state" in
        "running healthy"|"running ") pass "$svc : $state" ;;
        *) fail "$svc : $state" ;;
    esac
done
image=$(docker inspect -f '{{.Config.Image}}' "$($DC ps -q web)" 2>/dev/null)
info "image : ${image:-?}"

title "Application (accès local)"
health=$(curl -fsS "http://127.0.0.1:${WEB_PORT}/api/health" 2>/dev/null)
if [ -n "$health" ]; then pass "API : $health"; else fail "API injoignable sur 127.0.0.1:${WEB_PORT}"; fi
code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${WEB_PORT}/api/docs")
[ "$code" = "404" ] && pass "documentation de l'API désactivée (production)" || fail "/api/docs répond $code (ENVIRONMENT doit valoir production)"
code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${WEB_PORT}/api/sources")
[ "$code" = "401" ] && pass "données protégées sans connexion" || fail "/api/sources répond $code sans connexion"

title "Accès public (reverse proxy)"
if [ -z "$PUBLIC_URL" ] || echo "$PUBLIC_URL" | grep -q localhost; then
    info "PUBLIC_URL non renseignée : vérification ignorée"
else
    headers=$(curl -sS -D - -o /dev/null "$PUBLIC_URL/api/health" 2>&1)
    if echo "$headers" | grep -q "^HTTP/[0-9.]* 200"; then
        pass "$PUBLIC_URL joignable avec un certificat valide"
    else
        fail "$PUBLIC_URL : $(echo "$headers" | head -n 1)"
    fi
    echo "$headers" | grep -qi "^content-security-policy:" && pass "en-têtes de sécurité présents" || fail "en-tête Content-Security-Policy absent"
    echo "$headers" | grep -qi "^strict-transport-security:" && pass "HSTS actif" || info "HSTS absent (option du reverse proxy DSM)"
    code=$(curl -s -o /dev/null -w '%{http_code}' "http://${PUBLIC_URL#https://}/" 2>/dev/null)
    info "accès HTTP simple : code $code (301/308 = redirection vers HTTPS, conseillé)"
fi

title "Worker et sauvegardes"
if $DC exec -T worker sh -c 'touch /data/backups/.verif && rm /data/backups/.verif' 2>/dev/null; then
    pass "dossier backups accessible en écriture"
else
    fail "dossier backups non accessible en écriture (voir docs/deploiement-nas.md, étape 2)"
fi
if v=$($DC exec -T worker pg_dump --version 2>/dev/null); then
    pass "pg_dump disponible ($v)"
else
    fail "pg_dump absent de l'image : pas de sauvegarde possible"
fi
last=$(ls -1t backups/immo-*.dump 2>/dev/null | head -n 1)
[ -n "$last" ] && info "dernière sauvegarde : $last" || info "aucune sauvegarde encore (première vers $(env_value BACKUP_HOUR | grep . || echo 3) h 17)"
errors=$($DC logs --since 24h worker 2>/dev/null | grep -ci '"level": *"error"\|Traceback')
[ "$errors" = "0" ] && pass "aucune erreur dans les logs du worker (24 h)" || fail "$errors erreur(s) dans les logs du worker (24 h) : $DC logs worker"

title "Boîte mail des alertes"
if $DC exec -T worker recherches-immo check-imap; then pass "boîte IMAP accessible"; else fail "boîte IMAP inaccessible"; fi

title "Mémoire"
docker stats --no-stream --format '  {{.Name}} : {{.MemUsage}}' $($DC ps -q) 2>/dev/null
if [ -r /proc/meminfo ]; then
    avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
    [ "$avail" -ge 300 ] && pass "mémoire disponible sur la machine : ${avail} Mo" || fail "mémoire disponible faible : ${avail} Mo (< 300 Mo)"
fi

printf '\nRésultat : %s vérification(s) OK, %s échec(s).\n' "$OK" "$KO"
[ "$KO" -eq 0 ]
