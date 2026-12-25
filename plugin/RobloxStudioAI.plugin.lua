-- Roblox Studio AI Bridge Plugin
-- Local companion for the Roblox Studio AI Flask application.
local HttpService = game:GetService("HttpService")
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local Selection = game:GetService("Selection")

local BASE_URL = "http://127.0.0.1:5000"
local POLL_SECONDS = 2
local MAX_SNAPSHOT_INSTANCES = 1500
local MAX_SCRIPTS = 30

local toolbar = plugin:CreateToolbar("Roblox Studio AI")
local toggleButton = toolbar:CreateButton("RobloxStudioAI", "Abrir Roblox Studio AI", "")
toggleButton.ClickableWhenViewportHidden = true

local widgetInfo = DockWidgetPluginGuiInfo.new(
    Enum.InitialDockState.Right, false, false, 360, 520
)
local widget = plugin:CreateDockWidgetPluginGuiAsync("RobloxStudioAI_Bridge", widgetInfo)
widget.Title = "Roblox Studio AI"

local function make(className, parent, props)
    local obj = Instance.new(className)
    for key, value in pairs(props or {}) do
        pcall(function() obj[key] = value end)
    end
    obj.Parent = parent
    return obj
end

local root = make("Frame", widget, {Size=UDim2.fromScale(1,1), BackgroundColor3=Color3.fromRGB(18,21,29), BorderSizePixel=0})
local padding = make("UIPadding", root, {PaddingTop=UDim.new(0,14), PaddingBottom=UDim.new(0,14), PaddingLeft=UDim.new(0,14), PaddingRight=UDim.new(0,14)})
local layout = make("UIListLayout", root, {Padding=UDim.new(0,9), SortOrder=Enum.SortOrder.LayoutOrder})
local title = make("TextLabel", root, {Size=UDim2.new(1,0,0,34), BackgroundTransparency=1, Text="ROBLOX STUDIO AI", TextColor3=Color3.fromRGB(235,239,248), Font=Enum.Font.GothamBold, TextSize=16, TextXAlignment=Enum.TextXAlignment.Left})
local status = make("TextLabel", root, {Size=UDim2.new(1,0,0,36), BackgroundColor3=Color3.fromRGB(31,38,51), Text="Desconectado", TextColor3=Color3.fromRGB(190,199,214), Font=Enum.Font.Gotham, TextSize=12, TextWrapped=true})
local tokenBox = make("TextBox", root, {Size=UDim2.new(1,0,0,38), BackgroundColor3=Color3.fromRGB(31,38,51), TextColor3=Color3.fromRGB(240,243,250), PlaceholderText="Cole o token STUDIO_BRIDGE_TOKEN", Text="", ClearTextOnFocus=false, Font=Enum.Font.Code, TextSize=12})
local connectButton = make("TextButton", root, {Size=UDim2.new(1,0,0,38), BackgroundColor3=Color3.fromRGB(91,76,220), TextColor3=Color3.new(1,1,1), Text="Conectar e analisar projeto", Font=Enum.Font.GothamBold, TextSize=13})
local refreshButton = make("TextButton", root, {Size=UDim2.new(1,0,0,34), BackgroundColor3=Color3.fromRGB(39,49,66), TextColor3=Color3.new(1,1,1), Text="Enviar análise atualizada", Font=Enum.Font.Gotham, TextSize=12})
local info = make("TextLabel", root, {Size=UDim2.new(1,0,1,-205), BackgroundTransparency=1, TextColor3=Color3.fromRGB(145,157,178), TextWrapped=true, TextYAlignment=Enum.TextYAlignment.Top, TextXAlignment=Enum.TextXAlignment.Left, Font=Enum.Font.Gotham, TextSize=12, Text="A conexão é local. Planos propostos pela IA precisam ser aprovados no chat antes de serem enviados ao Studio."})

local token = plugin:GetSetting("BridgeToken") or ""
tokenBox.Text = token
local connected = false
local busy = false
local polling = false
local lastCommand = nil

local function request(method, path, body)
    local headers = {["X-Studio-Token"] = token}
    if body then headers["Content-Type"] = "application/json" end
    return HttpService:RequestAsync({
        Url = BASE_URL .. path,
        Method = method,
        Headers = headers,
        Body = body and HttpService:JSONEncode(body) or nil
    })
end

local function getPath(instance)
    local names = {}
    local current = instance
    while current and current ~= game do
        table.insert(names, 1, current.Name)
        current = current.Parent
    end
    return table.concat(names, "/")
end

local function captureSnapshot()
    local snapshot = {
        place_name = game.Name,
        game_id = tostring(game.GameId),
        captured_at = os.date("!%Y-%m-%dT%H:%M:%SZ"),
        instances = {},
        scripts = {}
    }
    local descendants = game:GetDescendants()
    for index = 1, math.min(#descendants, MAX_SNAPSHOT_INSTANCES) do
        local obj = descendants[index]
        table.insert(snapshot.instances, {
            name = obj.Name,
            class_name = obj.ClassName,
            path = getPath(obj)
        })
        if (#snapshot.scripts < MAX_SCRIPTS) and (obj:IsA("Script") or obj:IsA("LocalScript") or obj:IsA("ModuleScript")) then
            local item = {name=obj.Name, class_name=obj.ClassName, path=getPath(obj)}
            local ok, source = pcall(function() return obj.Source end)
            if ok and type(source) == "string" then
                item.source = string.sub(source, 1, 6000)
            else
                item.source_unavailable = true
            end
            table.insert(snapshot.scripts, item)
        end
    end
    return snapshot
end

local function sendSnapshot()
    local response = request("POST", "/api/studio/snapshot", captureSnapshot())
    if not response.Success then error("Servidor recusou o snapshot: " .. tostring(response.StatusCode)) end
    return true
end

local function resolvePath(path)
    if path == "" or path == nil then return game end
    local current = game
    for segment in string.gmatch(path, "[^/]+") do
        current = current:FindFirstChild(segment)
        if not current then error("Objeto não encontrado: " .. path) end
    end
    return current
end

local function decodeValue(value)
    if type(value) ~= "table" then return value end
    if value.type == "Vector3" then return Vector3.new(value.x or 0, value.y or 0, value.z or 0) end
    if value.type == "Color3" then return Color3.new(value.r or 1, value.g or 1, value.b or 1) end
    if value.type == "UDim2" then return UDim2.new(value.x_scale or 0, value.x_offset or 0, value.y_scale or 0, value.y_offset or 0) end
    if value.type == "Enum" and type(value.enum) == "string" and type(value.name) == "string" then
        local enumType = Enum[value.enum]
        if enumType then return enumType[value.name] end
    end
    error("Formato de propriedade estruturada não suportado.")
end

local function applyOperation(op)
    if op.op == "create" then
        local parent = resolvePath(op.path)
        local obj = Instance.new(op.class_name)
        obj.Name = op.name
        for key, value in pairs(op.properties or {}) do
            if key ~= "Source" then obj[key] = decodeValue(value) end
        end
        obj.Parent = parent
        return "Criado: " .. getPath(obj)
    elseif op.op == "set_property" then
        local obj = resolvePath(op.path)
        obj[op.property] = decodeValue(op.value)
        return "Atualizado: " .. op.path .. "." .. op.property
    elseif op.op == "set_source" then
        local obj = resolvePath(op.path)
        if not (obj:IsA("Script") or obj:IsA("LocalScript") or obj:IsA("ModuleScript")) then
            error("set_source só pode alterar Script, LocalScript ou ModuleScript.")
        end
        obj.Source = op.source
        return "Código atualizado: " .. op.path
    elseif op.op == "delete" then
        local obj = resolvePath(op.path)
        if obj == game or obj == workspace then error("Remoção deste objeto foi bloqueada.") end
        local pathBefore = getPath(obj)
        obj:Destroy()
        return "Removido: " .. pathBefore
    end
    error("Operação desconhecida.")
end

local function executeCommand(command)
    if command.command_id == lastCommand then return end
    local recording = nil
    pcall(function()
        recording = ChangeHistoryService:TryBeginRecording("Roblox Studio AI")
    end)
    local results = {}
    if not recording then
        local message = "O Studio não permitiu iniciar o registro de alterações. Saia do modo Play/Solo e tente novamente."
        lastCommand = command.command_id
        request("POST", "/api/studio/commands/" .. command.command_id .. "/result", {
            success = false,
            results = {},
            error = message
        })
        status.Text = message
        return
    end
    local ok, err = pcall(function()
        for _, op in ipairs(command.plan.operations) do
            table.insert(results, applyOperation(op))
        end
    end)
    if recording then
        pcall(function()
            ChangeHistoryService:FinishRecording(recording, ok and Enum.FinishRecordingOperation.Commit or Enum.FinishRecordingOperation.Cancel)
        end)
    end
    lastCommand = command.command_id
    request("POST", "/api/studio/commands/" .. command.command_id .. "/result", {
        success = ok,
        results = results,
        error = ok and "" or tostring(err)
    })
    if ok then
        status.Text = "Conectado · alterações aplicadas"
        info.Text = table.concat(results, "\n")
        sendSnapshot()
    else
        status.Text = "Erro ao executar alterações"
        info.Text = tostring(err)
    end
end

local function poll()
    while connected do
        task.wait(POLL_SECONDS)
        if connected and not busy then
            busy = true
            local ok, response = pcall(function() return request("GET", "/api/studio/commands/next") end)
            if ok and response.Success then
                local data = HttpService:JSONDecode(response.Body)
                if data.command then
                    local success, err = pcall(executeCommand, data.command)
                    if not success then status.Text = "Falha: " .. tostring(err) end
                end
            elseif ok then
                status.Text = "Falha na comunicação: " .. tostring(response.StatusCode)
            else
                status.Text = "Servidor indisponível: " .. tostring(response)
            end
            busy = false
        end
    end
end

connectButton.MouseButton1Click:Connect(function()
    token = tokenBox.Text:gsub("%s+", "")
    if token == "" then status.Text = "Informe o token do servidor."; return end
    plugin:SetSetting("BridgeToken", token)
    local ok, response = pcall(function() return request("GET", "/api/studio/status") end)
    if not ok or not response.Success then
        connected = false
        status.Text = "Não conectou. Confira se o Flask está aberto e o token está correto."
        return
    end
    connected = true
    status.Text = "Conectado ao servidor local."
    local sent, err = pcall(sendSnapshot)
    if not sent then status.Text = "Conectado, mas falhou ao analisar: " .. tostring(err) end
    if not polling then
        polling = true
        task.spawn(function() poll(); polling = false end)
    end
end)

refreshButton.MouseButton1Click:Connect(function()
    if not connected then status.Text = "Conecte primeiro."; return end
    local ok, err = pcall(sendSnapshot)
    status.Text = ok and "Análise do projeto enviada." or ("Erro: " .. tostring(err))
end)

toggleButton.Click:Connect(function()
    widget.Enabled = not widget.Enabled
end)

widget:BindToClose(function()
    connected = false
end)
