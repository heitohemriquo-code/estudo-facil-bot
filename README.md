# Roblox Studio AI

Assistente web especializado em desenvolvimento de jogos no Roblox Studio, com foco em Luau, arquitetura cliente-servidor, construção de mapas, sistemas, depuração, otimização e segurança.

## O que esta versão faz

- Interface própria de chat em português.
- Respostas geradas pelo Google Gemini.
- Histórico de conversa salvo localmente em SQLite.
- Instruções especializadas para desenvolvimento Roblox.
- Nova conversa sem apagar o histórico das conversas anteriores.

Esta é a primeira versão funcional do assistente web. Ela gera código e orientações, mas ainda não controla o Roblox Studio nem executa scripts dentro do jogo. Uma integração com Roblox Studio/MCP poderá ser desenvolvida em uma etapa posterior.

## Requisitos

- Python 3.10 ou superior.
- Uma chave de API do Google AI Studio.

## Instalação no Windows

1. Instale Python 3.10+.
2. Baixe este repositório pelo botão Code > Download ZIP e extraia a pasta.
3. Abra o terminal dentro da pasta do projeto.
4. Crie e ative um ambiente virtual:

   python -m venv .venv

   .\.venv\Scripts\activate

5. Instale as dependências:

   pip install -r requirements.txt

6. Copie .env.example para um arquivo chamado .env.
7. Abra .env e substitua cole_sua_chave_aqui pela sua chave Gemini. Nunca publique essa chave no GitHub.
8. Inicie:

   python app.py

9. Abra http://127.0.0.1:5000 no navegador.

## Segurança

- Não compartilhe sua chave Gemini.
- O arquivo .env está no .gitignore.
- Para publicar na internet, defina uma FLASK_SECRET_KEY forte, use HTTPS e configure COOKIE_SECURE=true.
- Não exponha o servidor de desenvolvimento do Flask diretamente à internet.

## Estrutura

- app.py: servidor Flask, endpoints e histórico.
- roblox_ai.py: integração Gemini e instruções da especialista.
- templates/index.html: interface do chat.
- static/style.css: estilos.
- data/: banco SQLite criado automaticamente.
