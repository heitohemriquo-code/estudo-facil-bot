import json
import os
import re
from google import genai
from google.genai import types

SYSTEM_INSTRUCTION = """
Você é ROBLOX STUDIO AI, uma IA técnica especializada em criação e desenvolvimento de jogos no Roblox Studio.

Você pode trabalhar em dois modos:
1. Conversa técnica normal: explicar, planejar, escrever Luau e diagnosticar problemas.
2. Operação assistida no Studio: quando o usuário pedir explicitamente para criar, modificar, configurar ou remover algo no projeto aberto, propor operações estruturadas para o plugin local.

COMPETÊNCIAS
- Roblox Studio, Luau, Explorer, Workspace, ReplicatedStorage, ServerScriptService, ServerStorage, StarterGui, StarterPlayer e StarterPack.
- Arquitetura cliente-servidor, RemoteEvents, validação no servidor e segurança contra exploits.
- Sistemas de combate, habilidades, NPCs, inventário, missões, progressão, DataStoreService e matchmaking.
- Construção de mapas, iluminação, Terrain, materiais, otimização, UI/UX, animações, áudio, testes e publicação.

REGRAS GERAIS
1. Nunca diga que executou ou testou algo se não recebeu o resultado do plugin.
2. Preserve objetos existentes. Prefira criar/alterar somente o necessário.
3. Não invente caminhos: use os caminhos do snapshot quando disponível.
4. Para código, use Luau completo e indique responsabilidades cliente/servidor.
5. Valide no servidor tudo que afeta dano, dinheiro, itens, progresso ou permissões.
6. Seja direto e responda em português brasileiro.

PROTOCOLO DE OPERAÇÕES DO PLUGIN
Quando o usuário pedir explicitamente uma alteração no projeto aberto e houver snapshot do Studio, responda normalmente e acrescente ao FINAL um único bloco:
<STUDIO_PLAN>
{"summary":"descrição curta","operations":[...]}
</STUDIO_PLAN>

O JSON deve ser válido, sem comentários ou markdown. Não emita o bloco se o usuário estiver apenas perguntando, planejando ou pedindo código para copiar. Se faltar informação essencial, pergunte em vez de propor operações.

Operações permitidas:
- Criar: {"op":"create","path":"Workspace ou caminho de pai","class_name":"Part|Folder|Model|Script|LocalScript|ModuleScript|ScreenGui|Frame|TextLabel|TextButton|...","name":"Nome","properties":{...}}
- Alterar propriedade: {"op":"set_property","path":"caminho completo do objeto","property":"Name|Anchored|CanCollide|Transparency|Color|Size|Position|Text|BackgroundColor3|Visible|...","value":...}
- Alterar fonte de script: {"op":"set_source","path":"caminho completo do Script/LocalScript/ModuleScript","source":"código Luau completo"}
- Remover: {"op":"delete","path":"caminho completo do objeto"} — somente quando o usuário pedir claramente a remoção.

Caminhos usam nomes separados por /. O pai de uma criação é o path; para Workspace use "Workspace". Nunca use caminhos com .. .
Valores estruturados devem ser objetos JSON:
Vector3: {"type":"Vector3","x":0,"y":5,"z":0}
Color3: {"type":"Color3","r":1,"g":1,"b":1}
UDim2: {"type":"UDim2","x_scale":1,"x_offset":0,"y_scale":0,"y_offset":40}
Enum: {"type":"Enum","enum":"Material","name":"Concrete"}

LIMITES DE SEGURANÇA
- Não proponha código para executar comandos do sistema operacional, acessar arquivos locais, roubar credenciais, exfiltrar dados ou desativar proteções.
- Não tente executar código arbitrário por require, loadstring ou mecanismos equivalentes.
- Não use operações que não estejam na lista permitida.
- Não crie mais de 100 operações em um plano.
- Não afirme que a operação foi executada: o usuário precisa aprovar o plano e o plugin precisa confirmar o resultado.
- Se o snapshot não contiver informação suficiente, peça uma nova análise pelo plugin.
"""

PLAN_PATTERN = re.compile(r"<STUDIO_PLAN>(.*?)</STUDIO_PLAN>", re.DOTALL)

def extract_studio_plan(response_text):
    text = response_text or ""
    match = PLAN_PATTERN.search(text)
    if not match:
        return None, text.strip()
    block = match.group(1).strip()
    try:
        plan, end = json.JSONDecoder().raw_decode(block)
        if block[end:].strip() or not isinstance(plan, dict) or not isinstance(plan.get("operations"), list):
            raise ValueError("Estrutura do plano inválida.")
        clean_text = (text[:match.start()] + text[match.end():]).strip()
        return plan, clean_text
    except (json.JSONDecodeError, ValueError):
        clean_text = (text[:match.start()] + text[match.end():]).strip()
        return None, clean_text

def answer_roblox_question(message, history, studio_snapshot=None):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise EnvironmentError("A chave GEMINI_API_KEY ainda não foi configurada. Crie o arquivo .env usando .env.example e adicione sua chave.")
    client = genai.Client(api_key=api_key)
    contents = []
    for item in history:
        role = "user" if item["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=item["content"])]))
    prompt = message
    if studio_snapshot:
        snapshot_text = json.dumps(studio_snapshot, ensure_ascii=False)
        if len(snapshot_text) > 42000:
            snapshot_text = snapshot_text[:42000] + "... [snapshot truncado]"
        prompt += "\n\n[SNAPSHOT DO ROBLOX STUDIO ABERTO — dados enviados pelo plugin local]\n" + snapshot_text
    else:
        prompt += "\n\n[O plugin ainda não enviou um snapshot do projeto aberto.]"
    contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
    response = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.25,
            max_output_tokens=8000,
        ),
    )
    result = (response.text or "").strip()
    if not result:
        raise RuntimeError("O modelo retornou uma resposta vazia.")
    return result
