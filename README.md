# Roblox Studio AI

Assistente local especializado em desenvolvimento Roblox, com chat Gemini e um plugin próprio para comunicação com o Roblox Studio.

## O que existe nesta versão

- Chat web com histórico SQLite.
- Contexto do projeto aberto enviado pelo plugin: hierarquia, nomes, classes e uma amostra limitada dos fontes de scripts.
- Planos de alteração gerados pela IA em formato estruturado.
- Aprovação explícita no chat antes de enviar operações ao plugin.
- Ponte local autenticada por token, limitada a `127.0.0.1`.
- Operações iniciais: criar instâncias de uma lista permitida, alterar propriedades permitidas, atualizar o conteúdo de Script/LocalScript/ModuleScript e remover objetos mediante pedido explícito e aprovação.

**Limites atuais:** esta é a primeira etapa da integração. Ainda não há geração avançada de Terrain, importação de modelos, captura automática do Output/erros de Play Solo, testes automatizados do jogo nem correção autônoma em ciclo fechado. O plugin não executa código arbitrário recebido da IA. A lista de classes e propriedades permitidas fica no servidor.

## Requisitos

- Windows 10/11.
- Python 3.10 ou superior.
- Chave Gemini do Google AI Studio.
- Roblox Studio.

## 1. Instalar o servidor

1. Baixe o repositório pelo botão **Code > Download ZIP** e extraia a pasta.
2. Abra o CMD dentro da pasta do projeto.
3. Crie e ative o ambiente:

   ```bat
   python -m venv .venv
   .venv\Scripts\activate
   ```

4. Instale as dependências:

   ```bat
   pip install -r requirements.txt
   ```

5. Copie `.env.example` para `.env`.
6. Crie uma chave Gemini em https://aistudio.google.com/apikey e coloque-a em `GEMINI_API_KEY`.
7. Gere um token exclusivo para a ponte local executando no CMD:

   ```bat
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

8. Copie o resultado para `STUDIO_BRIDGE_TOKEN=` no arquivo `.env`. Não compartilhe esse token nem a chave Gemini.
9. Salve o arquivo `.env` e inicie o servidor:

   ```bat
   python app.py
   ```

10. Mantenha essa janela do CMD aberta. A aplicação ficará em http://127.0.0.1:5000.

## 2. Instalar o plugin no Roblox Studio

1. Abra o arquivo `plugin/RobloxStudioAI.plugin.lua` deste repositório.
2. Copie todo o conteúdo.
3. No Roblox Studio, abra um projeto de teste.
4. No Explorer, clique com o botão direito em **ServerStorage** e escolha **Insert Object > Script**.
5. Renomeie o Script para `RobloxStudioAIPluginInstaller` e substitua todo o conteúdo pelo código do arquivo Lua.
6. Clique com o botão direito nesse Script e escolha **Save as Local Plugin** (Salvar como Plugin Local). Confirme a instalação.
7. Depois de salvar como plugin, remova o Script instalador de ServerStorage para não deixá-lo no jogo.
8. Na aba **Plugins**, abra **Roblox Studio AI**. Se o Studio solicitar permissão para comunicar com `127.0.0.1`, permita somente se você iniciou este servidor local e reconhece o plugin.

## 3. Conectar

1. Confirme que o servidor Flask continua aberto.
2. No painel do plugin, cole o mesmo valor de `STUDIO_BRIDGE_TOKEN` que está no `.env`.
3. Clique em **Conectar e analisar projeto**.
4. O plugin deve mostrar o estado conectado. Ele envia um snapshot inicial e continua verificando se há comandos aprovados.
5. Volte ao chat em http://127.0.0.1:5000 e peça para analisar ou alterar o projeto aberto.

## 4. Teste seguro

Faça primeiro um teste em um projeto descartável:

1. Conecte o plugin e aguarde o snapshot.
2. No chat, peça: **"No projeto aberto, crie uma pasta chamada AI_Test dentro de Workspace."**
3. Confira o plano e clique em **Aprovar e executar no Roblox Studio**.
4. O plugin deve criar a pasta no Explorer.
5. Peça para criar uma Part dentro de `Workspace/AI_Test`, aprove o plano e confira o resultado.
6. Remova os objetos de teste manualmente quando terminar.

Se a IA não propuser operações, confirme que o plugin está conectado e envie uma nova análise pelo botão do painel. A IA só deve emitir um plano quando o pedido for claramente uma solicitação de alteração.

## Segurança e privacidade

- O servidor escuta apenas em `127.0.0.1`; não o exponha diretamente à internet.
- O plugin usa um token local enviado no cabeçalho `X-Studio-Token`.
- A IA não aplica planos automaticamente: cada plano precisa de aprovação no chat.
- O servidor valida o formato, os tipos de operação, classes e propriedades antes de enfileirar.
- O plugin limita as operações ao conjunto definido no código e não aceita `loadstring` nem comandos de sistema.
- O snapshot inclui nomes, caminhos e classes de até 1.500 instâncias, além de até 30 fontes de scripts truncados em 6.000 caracteres cada. Esses dados são enviados ao servidor local e usados como contexto na chamada Gemini.
- Faça backup do lugar antes de aprovar mudanças em projetos importantes. A aprovação não substitui revisão técnica.
- Nunca publique `.env` ou o token no GitHub.

## Arquivos principais

- `app.py`: servidor Flask, chat e endpoints do plugin.
- `roblox_ai.py`: integração Gemini, instruções e extração de planos.
- `studio_bridge.py`: autenticação, validação e fila de operações.
- `plugin/RobloxStudioAI.plugin.lua`: painel do Studio, snapshot e execução das operações permitidas.
- `templates/index.html`: chat e botão de aprovação.
- `static/style.css`: interface.
- `data/roblox_ai.db`: histórico, snapshot, planos e fila local.
