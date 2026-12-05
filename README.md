# Plataforma de Gestão Hospitalar Veterinária - HVU/UEMA

## 🎯 Sobre o projeto

Este projeto propõe uma nova plataforma responsiva para apoiar as atividades administrativas e assistenciais do Hospital Veterinário Universitário da Universidade Estadual do Maranhão (HVU/UEMA). A solução busca melhorar a usabilidade e o desempenho do sistema atual e facilitar o acesso por diferentes dispositivos.

## 👨‍💻 Funcionalidades previstas

O sistema deverá apoiar o cadastro de tutores e animais, recepção, triagem e organização da fila por ordem de chegada e gravidade, consultas, exames, procedimentos, internações, vacinação e testes rápidos. Também prevê o histórico clínico, o gerenciamento de profissionais e escalas e a geração de relatórios e indicadores.

Os tutores poderão consultar remotamente informações autorizadas sobre seus animais, como exames, procedimentos e evolução do atendimento. O acesso será controlado por perfis e permissões, sem permitir que tutores alterem registros clínicos ou administrativos.

## 🛠️ Tecnologias

* **Back-end:** Python 3.12+ e Django 6.1 (padrão MVT)
* **Front-end:** HTML, CSS e JavaScript
* **Banco de dados:** SQLite (protótipo acadêmico) e PostgreSQL (produção)
* **Modelagem:** UML com PlantUML

## 🚀 Como rodar o projeto

Requisitos: Python 3.12 ou superior e Git.

```powershell
# 1. Clonar o repositório
git clone https://github.com/pv-Chagas/uema-sistema-de-gestao-hospital-veterinario.git
cd uema-sistema-de-gestao-hospital-veterinario

# 2. Criar e ativar o ambiente virtual
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Instalar as dependências
pip install -r requirements.txt

# 4. Rodar o servidor
cd hvu_sistema_web
python manage.py runserver
```

Acesse http://127.0.0.1:8000/ no navegador.

> No Linux/macOS, ative o ambiente com `source .venv/bin/activate`.

## 📚 Documentação do projeto

* **Especificação de Requisitos e Modelagem (Google Docs):** [Acessar Documento](https://docs.google.com/document/d/1UVs-dYqFcXIGaVfowPNE-BEyQNOiDCd8h1k6qIecHkg/edit?usp=sharing)
* **Diagramas UML:** Disponíveis na pasta `/docs/uml` deste repositório.

## 👥 Colaboradores

* Nilson Lucas Pereira Abrantes
* Paulo Victor Chagas Carvalho
* Paulo Vitor Fontes Nascimento
* Thassia Raquel Silva Ribeiro

Curso de Engenharia de Computação – Universidade Estadual do Maranhão (UEMA)