# Plataforma de Gestão Hospitalar Veterinária - HVU/UEMA

## 🎯 Sobre o projeto

Este projeto propõe uma nova plataforma responsiva para apoiar as atividades administrativas e assistenciais do Hospital Veterinário Universitário da Universidade Estadual do Maranhão (HVU/UEMA). A solução busca melhorar a usabilidade e o desempenho do sistema atual e facilitar o acesso por diferentes dispositivos.

## 👨‍💻 Funcionalidades previstas

O sistema deverá apoiar o cadastro de tutores e animais, recepção, triagem e organização da fila por ordem de chegada e gravidade, consultas, exames, procedimentos, internações, vacinação e testes rápidos. Também prevê o histórico clínico, o gerenciamento de profissionais e escalas e a geração de relatórios e indicadores.

Os tutores poderão consultar remotamente informações autorizadas sobre seus animais, como exames, procedimentos e evolução do atendimento. O acesso será controlado por perfis e permissões, sem permitir que tutores alterem registros clínicos ou administrativos.

## 🛠️ Tecnologias

* **Back-end:** Python 3.12+ e Django 6.1 (padrão MVT)
* **Front-end:** HTML, CSS e JavaScript
* **Banco de dados:** MySQL 8.4+
* **Modelagem:** UML com PlantUML

## 🚀 Como rodar o projeto

Requisitos: Python 3.12 ou superior, Git e MySQL 8.4 ou superior (instalado na máquina ou via Docker).

### Banco de dados MySQL

**Opção A – Docker (recomendada):** na raiz do repositório, rode `docker compose up -d`. Isso sobe um MySQL 8.4 na porta **3307** já com banco `hvu`, usuário `hvu` e senha `hvu`.

**Opção B – MySQL instalado na máquina (8.4+):** crie o banco e o usuário:

```sql
CREATE DATABASE hvu CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'hvu'@'localhost' IDENTIFIED BY 'hvu';
GRANT ALL PRIVILEGES ON hvu.* TO 'hvu'@'localhost';
GRANT ALL PRIVILEGES ON test_hvu.* TO 'hvu'@'localhost';  -- banco usado pelos testes
```

> No Linux/WSL, o `mysqlclient` precisa das bibliotecas de compilação: `sudo apt install pkg-config libmysqlclient-dev python3-dev build-essential`. No Windows, o `pip` instala um pacote pronto.

### Aplicação

```powershell
# 1. Clonar o repositório
git clone https://github.com/pv-Chagas/uema-sistema-de-gestao-hospital-veterinario.git
cd uema-sistema-de-gestao-hospital-veterinario

# 2. Criar e ativar o ambiente virtual
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Instalar as dependências
pip install -r requirements.txt

# 4. Informar a conexão com o banco (exemplo para o Docker; veja .env.example)
$env:DB_PASSWORD = ""
$env:DB_PORT = "3307"

# 5. Criar as tabelas e um usuário administrador
cd hvu_sistema_web
python manage.py migrate
python manage.py createsuperuser

# 6. Rodar o servidor
python manage.py runserver
```

Acesse http://127.0.0.1:8000/ no navegador e entre com o e-mail e a senha do administrador.

### Configuração por variáveis de ambiente

As variáveis estão listadas em [`.env.example`](.env.example): `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` e `DB_*` (conexão com o MySQL; padrão `hvu@127.0.0.1:3306`, banco `hvu`). Para um teste rápido sem MySQL, use `DB_ENGINE=sqlite`. Com `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY` é obrigatória.

### Testes e qualidade (RNF15)

```powershell
pip install -r requirements-dev.txt

# Lint e formatação (PEP 8) – na raiz do repositório
ruff check .
ruff format --check .

# Testes com cobertura (mínimo de 70%) – dentro de hvu_sistema_web
cd hvu_sistema_web
coverage run --rcfile=../pyproject.toml manage.py test
coverage report --rcfile=../pyproject.toml
```

> No Linux/macOS, ative o ambiente com `source .venv/bin/activate` e defina as variáveis com `export DB_PORT=3307`.

### Dados de teste (seed)

Para preencher o banco com dados fictícios de todos os módulos (usuários, tutores, animais, um mês de
atendimentos com triagens, consultas, exames, internações e vacinas, a fila de hoje, a agenda, as escalas
e pedidos do portal e de pesquisa):

```bash
cd hvu_sistema_web
python manage.py seed                      # opções: --animais 120 --dias 60 --senha 'Outra-Senha'
```

Há um usuário por perfil, todos com a senha `Hvu@Teste2026`: `recepcao@demo.hvu`, `tecnico@demo.hvu`,
`veterinario@demo.hvu`, `professor@demo.hvu`, `estudante@demo.hvu`, `direcao@demo.hvu`,
`administrador@demo.hvu` e `tutor@demo.hvu` (acesso ao portal). Rodar de novo não duplica dados; para
recomeçar do zero, `python manage.py flush` (apaga **tudo**) e o seed. O comando se recusa a rodar com
`DJANGO_DEBUG=false`.

## 📚 Documentação do projeto

* **Especificação de Requisitos e Modelagem (Google Docs):** [Acessar Documento](https://docs.google.com/document/d/1UVs-dYqFcXIGaVfowPNE-BEyQNOiDCd8h1k6qIecHkg/edit?usp=sharing)
* **Diagramas UML:** Disponíveis na pasta `/docs/uml` deste repositório.
* **Implantação:** [docs/IMPLANTACAO.md](docs/IMPLANTACAO.md) – produção, backup diário e teste de restauração.
* **Qualidade:** [docs/QUALIDADE.md](docs/QUALIDADE.md) – teste de carga, compatibilidade de navegadores e roteiro de usabilidade (SUS).

## 👥 Colaboradores

* Nilson Lucas Pereira Abrantes
* Paulo Victor Chagas Carvalho
* Paulo Vitor Fontes Nascimento
* Thassia Raquel Silva Ribeiro

Curso de Engenharia de Computação – Universidade Estadual do Maranhão (UEMA)