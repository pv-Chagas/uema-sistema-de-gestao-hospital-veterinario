#!/usr/bin/env bash
# Restaura um backup gerado por backup.sh (RNF04).
#
# Uso: deploy/restaurar.sh <carimbo>   (ex.: 20261209-020000)
#
# Por segurança, o destino padrão é um banco SEPARADO (hvu_restauracao) e uma pasta separada de anexos:
# serve para o teste mensal de restauração sem tocar na produção. Para restaurar de verdade, defina
# RESTAURAR_DB_NAME e RESTAURAR_MEDIA com os destinos reais, com o sistema parado.
#
# Variáveis: DB_USER, DB_PASSWORD, DB_HOST, DB_PORT (usuário com permissão de criar o banco de destino)
set -euo pipefail

CARIMBO=${1:?Informe o carimbo do backup, ex.: 20261209-020000}
BACKUP_DIR=${BACKUP_DIR:-/var/backups/hvu}
DB_USER=${DB_USER:-hvu}
DB_HOST=${DB_HOST:-127.0.0.1}
DB_PORT=${DB_PORT:-3306}
DESTINO_DB=${RESTAURAR_DB_NAME:-hvu_restauracao}
DESTINO_MEDIA=${RESTAURAR_MEDIA:-$BACKUP_DIR/restauracao-$CARIMBO/media}
export MYSQL_PWD=${DB_PASSWORD:?Defina DB_PASSWORD}

cd "$BACKUP_DIR"
echo "[$(date -Is)] Conferindo a integridade dos arquivos"
sha256sum -c "backup-$CARIMBO.sha256"

MYSQL=(mysql -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER")
echo "[$(date -Is)] Restaurando o banco em '$DESTINO_DB'"
"${MYSQL[@]}" -e "CREATE DATABASE IF NOT EXISTS \`$DESTINO_DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
gunzip -c "banco-$CARIMBO.sql.gz" | "${MYSQL[@]}" "$DESTINO_DB"

echo "[$(date -Is)] Restaurando os anexos em '$DESTINO_MEDIA'"
mkdir -p "$DESTINO_MEDIA"
tar -xzf "anexos-$CARIMBO.tar.gz" -C "$DESTINO_MEDIA"

echo "[$(date -Is)] Conferência: registros por tabela principal"
"${MYSQL[@]}" "$DESTINO_DB" -e "
  SELECT 'usuarios' tabela, COUNT(*) total FROM contas_usuario UNION ALL
  SELECT 'tutores', COUNT(*) FROM cadastros_tutor UNION ALL
  SELECT 'animais', COUNT(*) FROM cadastros_animal UNION ALL
  SELECT 'atendimentos', COUNT(*) FROM recepcao_atendimento UNION ALL
  SELECT 'consultas', COUNT(*) FROM clinico_consulta UNION ALL
  SELECT 'auditoria', COUNT(*) FROM auditoria_registroauditoria;"
echo "[$(date -Is)] Arquivos de anexos restaurados: $(find "$DESTINO_MEDIA" -type f | wc -l)"
