#!/usr/bin/env bash
# Backup diário do banco MySQL e dos anexos de exames, com retenção de 30 dias (RNF04).
#
# Uso (cron, todo dia às 02:00):
#   0 2 * * * /opt/hvu/deploy/backup.sh >> /var/log/hvu-backup.log 2>&1
#
# Variáveis (as mesmas do sistema): DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DJANGO_MEDIA_ROOT
# Opcionais: BACKUP_DIR (padrão /var/backups/hvu), BACKUP_RETENCAO_DIAS (padrão 30)
set -euo pipefail

DB_NAME=${DB_NAME:-hvu}
DB_USER=${DB_USER:-hvu}
DB_HOST=${DB_HOST:-127.0.0.1}
DB_PORT=${DB_PORT:-3306}
BACKUP_DIR=${BACKUP_DIR:-/var/backups/hvu}
RETENCAO=${BACKUP_RETENCAO_DIAS:-30}
RAIZ=$(cd "$(dirname "$0")/.." && pwd)
MEDIA=${DJANGO_MEDIA_ROOT:-$RAIZ/hvu_sistema_web/media}
CARIMBO=$(date +%Y%m%d-%H%M%S)

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

# A senha vai por variável de ambiente, não pela linha de comando (não aparece no `ps`).
export MYSQL_PWD=${DB_PASSWORD:?Defina DB_PASSWORD}

BANCO="$BACKUP_DIR/banco-$CARIMBO.sql.gz"
ANEXOS="$BACKUP_DIR/anexos-$CARIMBO.tar.gz"

echo "[$(date -Is)] Backup do banco $DB_NAME em $BANCO"
mysqldump --single-transaction --routines --triggers --no-tablespaces --default-character-set=utf8mb4 \
  -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" "$DB_NAME" | gzip -9 > "$BANCO.parcial"
mv "$BANCO.parcial" "$BANCO"

echo "[$(date -Is)] Backup dos anexos ($MEDIA) em $ANEXOS"
if [ -d "$MEDIA" ]; then
  tar -czf "$ANEXOS.parcial" -C "$MEDIA" .
else
  tar -czf "$ANEXOS.parcial" --files-from /dev/null
fi
mv "$ANEXOS.parcial" "$ANEXOS"

(cd "$BACKUP_DIR" && sha256sum "$(basename "$BANCO")" "$(basename "$ANEXOS")" > "backup-$CARIMBO.sha256")

echo "[$(date -Is)] Removendo backups com mais de $RETENCAO dias"
find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'banco-*.sql.gz' -o -name 'anexos-*.tar.gz' -o -name 'backup-*.sha256' \) \
  -mtime +"$RETENCAO" -print -delete

echo "[$(date -Is)] Concluído: $(du -h "$BANCO" | cut -f1) (banco), $(du -h "$ANEXOS" | cut -f1) (anexos)"
