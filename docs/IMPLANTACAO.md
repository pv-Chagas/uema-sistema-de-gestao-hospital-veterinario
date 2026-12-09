# Implantação e operação – HVU/UEMA

Roteiro para colocar o sistema em produção e mantê-lo (RNF02, RNF04, RNF08, RNF12, RNF14).

## 1. Requisitos do servidor

- Linux com Python 3.12, `nginx` e cliente MySQL (`mysqldump`, `mysql`).
- **MySQL 8.4 ou superior** (exigência do Django 6.1), com `utf8mb4`.
- Certificado HTTPS válido para o domínio (ex.: emitido pela STI/UEMA ou Let's Encrypt).

## 2. Variáveis de ambiente de produção

| Variável | Exemplo | Observação |
|---|---|---|
| `DJANGO_DEBUG` | `false` | Liga HTTPS obrigatório, cookies seguros e HSTS. |
| `DJANGO_SECRET_KEY` | (60+ caracteres aleatórios) | Obrigatória. Trocar invalida sessões e os pseudônimos da exportação de pesquisa. |
| `DJANGO_ALLOWED_HOSTS` | `hvu.uema.br` | |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://hvu.uema.br` | |
| `DJANGO_ATRAS_DE_PROXY` | `true` | Quando o nginx termina o HTTPS e repassa `X-Forwarded-Proto`. |
| `DJANGO_HSTS_SECONDS` | `31536000` | Comece com `3600` na primeira semana. |
| `DJANGO_MEDIA_ROOT` | `/var/lib/hvu/media` | Anexos de exames. **Não** publique essa pasta no nginx. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | | Banco MySQL. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | | Obrigatório em produção (aviso ao tutor – RF20). |
| `DEFAULT_FROM_EMAIL` | `HVU/UEMA <nao-responda@uema.br>` | |
| `HVU_URL_BASE` | `https://hvu.uema.br` | Usado nos links dos e-mails. |
| `DJANGO_LOG_LEVEL` | `WARNING` | Logs vão para a saída padrão (journald). |

Gere a chave com:

```bash
python -c "import secrets; print(secrets.token_urlsafe(60))"
```

## 3. Primeira instalação

```bash
git clone <repositório> /opt/hvu && cd /opt/hvu
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd hvu_sistema_web
../.venv/bin/python manage.py check --deploy      # deve terminar sem problemas
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py collectstatic --noinput
../.venv/bin/python manage.py createsuperuser
```

Serviço (systemd), com as variáveis em `/etc/hvu/ambiente` (permissão 600):

```ini
# /etc/systemd/system/hvu.service
[Unit]
Description=HVU/UEMA
After=network.target

[Service]
User=hvu
WorkingDirectory=/opt/hvu/hvu_sistema_web
EnvironmentFile=/etc/hvu/ambiente
ExecStart=/opt/hvu/.venv/bin/gunicorn hvu_sistema_web.wsgi:application --bind 127.0.0.1:8000 --workers 4 --threads 4 --timeout 60
Restart=always

[Install]
WantedBy=multi-user.target
```

nginx (trecho):

```nginx
server {
    listen 443 ssl;
    server_name hvu.uema.br;
    client_max_body_size 12m;            # anexos de exames até 10 MB

    location /static/ { alias /opt/hvu/hvu_sistema_web/staticfiles/; }
    # /arquivos/ (anexos) NÃO é publicado: o download passa pelo Django, que confere o perfil e audita.
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
server { listen 80; server_name hvu.uema.br; return 301 https://$host$request_uri; }
```

## 4. Atualização de versão

```bash
cd /opt/hvu && git pull
.venv/bin/pip install -r requirements.txt
cd hvu_sistema_web
/opt/hvu/deploy/backup.sh                         # sempre antes de migrar
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart hvu
```

## 5. Backup diário (RNF04)

`deploy/backup.sh` gera, a cada execução:

- `banco-AAAAMMDD-HHMMSS.sql.gz`: `mysqldump` consistente (`--single-transaction`), sem travar o sistema;
- `anexos-AAAAMMDD-HHMMSS.tar.gz`: a pasta de anexos de exames;
- `backup-AAAAMMDD-HHMMSS.sha256`: somas de verificação dos dois arquivos.

Arquivos com mais de 30 dias são apagados (`BACKUP_RETENCAO_DIAS`). A pasta de destino fica com permissão 700.

```cron
# crontab do usuário hvu
0 2 * * * set -a; . /etc/hvu/ambiente; set +a; BACKUP_DIR=/var/backups/hvu /opt/hvu/deploy/backup.sh >> /var/log/hvu-backup.log 2>&1
```

Copie `/var/backups/hvu` para outro servidor ou para o armazenamento da UEMA (ex.: `rsync` noturno). Backup que fica só no mesmo disco não protege contra perda do servidor.

## 6. Teste de restauração (mensal)

`deploy/restaurar.sh <carimbo>` confere as somas, restaura o banco em **`hvu_restauracao`** e os anexos numa pasta separada, sem tocar na produção, e mostra a contagem de registros das tabelas principais.

```bash
set -a; . /etc/hvu/ambiente; set +a
DB_USER=root DB_PASSWORD=... BACKUP_DIR=/var/backups/hvu /opt/hvu/deploy/restaurar.sh 20261209-020000
```

Roteiro:

1. Restaurar o backup mais recente com o comando acima.
2. Comparar as contagens com a produção (diferença só dos registros do dia).
3. Subir uma instância apontando para `hvu_restauracao` (`DB_NAME=hvu_restauracao`) e abrir um prontuário com anexo.
4. Registrar data, carimbo restaurado e resultado na planilha de controle.
5. `DROP DATABASE hvu_restauracao;` e apagar a pasta restaurada.

Restauração real (desastre): pare o serviço, defina `RESTAURAR_DB_NAME=hvu` e `RESTAURAR_MEDIA=<DJANGO_MEDIA_ROOT>` e rode o script.

> Validado em 09/12/2026 contra o MySQL 8.4 local: backup, retenção (arquivo de 40 dias removido), conferência das somas e restauração em banco separado.

## 7. Monitoramento e registros (RNF12)

- Erros e avisos da aplicação: `journalctl -u hvu`.
- Ações dos usuários (login, acessos a prontuários, alterações): tela **Auditoria** (perfil Administrador). O registro é imutável.
- Falha no envio de e-mail ao tutor é registrada no log e não interrompe o atendimento.
