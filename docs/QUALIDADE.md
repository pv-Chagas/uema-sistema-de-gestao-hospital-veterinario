# Qualidade: desempenho, compatibilidade e usabilidade

Roteiros e resultados para RNF03, RNF05, RNF11 e RNF15.

## 1. Testes automatizados (RNF15)

```bash
cd hvu_sistema_web
DB_PASSWORD=hvu DB_PORT=3307 ../.venv/bin/coverage run --rcfile=../pyproject.toml manage.py test
../.venv/bin/coverage report --rcfile=../pyproject.toml
cd .. && .venv/bin/ruff check . && .venv/bin/ruff format --check .
```

Os testes rodam no MySQL (o mesmo banco de produção) e cobrem as regras de negócio, as permissões por perfil e a auditoria. Meta: cobertura mínima de 70%.

## 2. Teste de carga – 50 usuários simultâneos (RNF03)

Requisito: telas respondem em até 3 segundos com 50 usuários simultâneos.

```bash
# banco separado, com dados fictícios
cd hvu_sistema_web
DB_NAME=hvu_carga ../.venv/bin/python manage.py migrate
DB_NAME=hvu_carga ../.venv/bin/python manage.py seed --animais 300
DB_NAME=hvu_carga ../.venv/bin/gunicorn hvu_sistema_web.wsgi:application --bind 127.0.0.1:8765 --workers 4 --threads 4
# em outro terminal
python scripts/teste_carga.py --url http://127.0.0.1:8765 --senha 'Hvu@Teste2026' --usuarios 50 --duracao 60
```

O script (só biblioteca padrão) distribui os usuários entre recepção, veterinário, técnico e direção, cada um navegando pelas telas do seu perfil com ~1 s entre cliques. Sai com código 1 se houver erro ou resposta acima do limite.

**Resultado em 09/12/2026** (notebook de desenvolvimento, WSL2, MySQL 8.4 em Docker, gunicorn 4×4):

| Métrica | Valor |
|---|---|
| Requisições em 60 s | 2.727 |
| Erros | 0 |
| p95 geral | 0,073 s |
| Pior tela (p95) | Relatório por período: 0,077 s |
| Login (POST) p95 | 1,74 s (hash de senha proposital, PBKDF2) |
| Respostas acima de 3 s | 0 |

O histórico clínico usa um número fixo de consultas ao banco por animal (testado com `assertNumQueries`), então não piora com o tamanho do prontuário.

## 3. Compatibilidade de navegadores (RNF11)

O sistema usa HTML e CSS padrão, sem frameworks; o JavaScript é opcional (as telas funcionam sem ele, apenas sem a atualização automática da fila). Recursos mais novos usados: `:has()` no CSS (só realce visual da opção marcada) e `fetch`.

Checklist por navegador (marque ao testar):

| Verificação | Chrome | Firefox | Edge | Safari (iOS) | Chrome (Android) |
|---|---|---|---|---|---|
| Login, bloqueio após 5 tentativas e saída | ☐ | ☐ | ☐ | ☐ | ☐ |
| Menu recolhível no celular | ☐ | ☐ | ☐ | ☐ | ☐ |
| Agendamento: horários ocupados somem do seletor | ☐ | ☐ | ☐ | ☐ | ☐ |
| Fila atualiza sozinha (15 s) | ☐ | ☐ | ☐ | ☐ | ☐ |
| Triagem: botões de gravidade e turno | ☐ | ☐ | ☐ | ☐ | ☐ |
| Anexo de exame (PDF e foto da câmera) | ☐ | ☐ | ☐ | ☐ | ☐ |
| Tabelas viram cartões em tela estreita | ☐ | ☐ | ☐ | ☐ | ☐ |
| Exportação CSV/PDF dos relatórios | ☐ | ☐ | ☐ | ☐ | ☐ |
| Navegação só pelo teclado (Tab, Enter, foco visível) | ☐ | ☐ | ☐ | — | — |

Versões mínimas sugeridas: as duas últimas versões de cada navegador.

## 4. Teste de usabilidade com a escala SUS (RNF05)

**Meta:** pontuação SUS média ≥ 70 e registro de chegada + triagem em até 2 minutos.

### Participantes e preparo
- 5 a 8 pessoas: recepção, técnicos e veterinários do HVU (ao menos 2 de cada função, se possível).
- Banco de homologação com `manage.py seed`; um computador e um celular.
- Um observador cronometra e anota dúvidas, sem ajudar.

### Tarefas
1. **Recepção:** cadastrar um tutor novo com consentimento e um animal.
2. **Recepção:** agendar uma consulta para amanhã às 9h com um veterinário.
3. **Recepção + Técnico (cronometrar):** registrar a chegada de um animal sem agendamento e fazer a triagem como urgente. Meta: até 2 minutos.
4. **Veterinário:** chamar o próximo da fila, registrar diagnóstico e conduta, solicitar um hemograma e finalizar.
5. **Técnico:** registrar o resultado do hemograma anexando um PDF e marcar como visível ao tutor.
6. **Veterinário:** internar um animal, registrar uma evolução e dar alta.
7. **Direção:** gerar o relatório do mês e exportar em PDF.

### Questionário SUS (1 = discordo totalmente … 5 = concordo totalmente)
1. Eu usaria este sistema com frequência.
2. Achei o sistema desnecessariamente complexo.
3. Achei o sistema fácil de usar.
4. Eu precisaria de ajuda técnica para conseguir usar o sistema.
5. As funções do sistema estão bem integradas.
6. O sistema tem muita inconsistência.
7. A maioria das pessoas aprenderia a usar o sistema rapidamente.
8. Achei o sistema muito complicado de usar.
9. Eu me senti confiante usando o sistema.
10. Precisei aprender muitas coisas antes de conseguir usar o sistema.

**Cálculo:** itens ímpares: nota − 1; itens pares: 5 − nota; some e multiplique por 2,5 (0 a 100).

### Registro dos resultados

| Participante | Função | Tempo tarefa 3 | Tarefas concluídas (de 7) | SUS | Observações |
|---|---|---|---|---|---|
| P1 | | | | | |
| P2 | | | | | |
