' ====================================================================
' Saimo TV - Lançador OTA (saimo-tv-roku-ota)
'
' 1. Lê o ota.json do GitHub (qual é a biblioteca mais nova).
' 2. Baixa a biblioteca (ComponentLibrary). Se um endereço falhar, tenta o
'    próximo; por último, a última versão que funcionou nesta TV.
' 3. Cria o app (SaimoLib:MainScene) dentro desta Scene e liga "montado".
' 4. Vigia: se uma versão nova fechar sozinha 2 vezes antes de 20 s, a próxima
'    abertura usa a última versão boa (e depois tenta a nova de novo).
' ====================================================================

sub init()
    m.fundo = m.top.findNode("fundo")
    m.faixa = m.top.findNode("faixa")
    m.status = m.top.findNode("status")
    m.detalhe = m.top.findNode("detalhe")
    m.reg = CreateObject("roRegistrySection", "SaimoOTA")
    m.info = CreateObject("roAppInfo")
    m.app = invalid
    m.lib = invalid
    m.tentativas = []
    m.idx = 0
    m.atual = invalid
    m.erroNaTela = false

    m.demora = CreateObject("roSGNode", "Timer")
    m.demora.duration = 5
    m.demora.observeField("fire", "onDemora")

    m.estavel = CreateObject("roSGNode", "Timer")
    m.estavel.duration = 20
    m.estavel.observeField("fire", "marcarBoa")

    comecar()
end sub

sub comecar()
    m.erroNaTela = false
    m.idx = 0
    m.tentativas = []
    m.faixa.visible = false
    m.status.text = ""
    m.detalhe.text = ""
    m.demora.control = "start"

    m.meta = CreateObject("roSGNode", "OtaMetaTask")
    urls = []
    for each chave in ["ota_meta_1", "ota_meta_2"]
        u = m.info.GetValue(chave)
        if u <> invalid and u <> "" then urls.Push(u)
    end for
    m.meta.urls = urls
    m.meta.observeField("resultado", "onMeta")
    m.meta.control = "RUN"
end sub

sub onDemora()
    if m.app <> invalid or m.erroNaTela then return
    m.faixa.visible = true
    m.status.text = "Carregando o Saimo TV..."
    if m.atual <> invalid then m.detalhe.text = "Versão " + m.atual.tag
end sub

' ---------------- escolha das versões ----------------

sub onMeta()
    res = m.meta.resultado
    m.meta = invalid
    boaTag = lerReg("tag_boa")
    boaUrls = lerListaReg("urls_boa")

    nova = invalid
    if res <> invalid and res.ok = true and res.tag <> "" then
        nova = { tag: res.tag, urls: res.urls }
    end if

    lista = []
    if nova <> invalid then
        falhas = lerReg("falhas_" + nova.tag).ToInt()
        if falhas >= 2 and boaTag <> "" and boaTag <> nova.tag and boaUrls.Count() > 0 then
            ' A nova caiu 2 vezes seguidas: desta vez usa a boa e zera, para tentar a nova na próxima.
            gravarReg("falhas_" + nova.tag, "0")
            adicionar(lista, boaTag, boaUrls)
            adicionar(lista, nova.tag, nova.urls)
        else
            adicionar(lista, nova.tag, nova.urls)
            if boaTag <> "" and boaTag <> nova.tag then adicionar(lista, boaTag, boaUrls)
        end if
    else if boaTag <> "" and boaUrls.Count() > 0 then
        adicionar(lista, boaTag, boaUrls)
    end if
    padrao = m.info.GetValue("ota_lib_padrao")
    if padrao <> invalid and padrao <> "" then adicionar(lista, "padrao", [padrao])

    m.tentativas = lista
    m.idx = 0
    carregarProxima()
end sub

sub adicionar(lista as Object, tag as String, urls as Object)
    for each u in urls
        lista.Push({ tag: tag, url: u, urls: urls })
    end for
end sub

' ---------------- carga da biblioteca ----------------

sub carregarProxima()
    if m.lib <> invalid then
        m.lib.unobserveField("loadStatus")
        m.top.removeChild(m.lib)
        m.lib = invalid
    end if
    if m.idx >= m.tentativas.Count() then
        mostrarErro()
        return
    end if
    m.atual = m.tentativas[m.idx]
    print "[ota] carregando "; m.atual.tag; " de "; m.atual.url
    m.lib = m.top.createChild("ComponentLibrary")
    m.lib.observeField("loadStatus", "onLib")
    m.lib.uri = m.atual.url
end sub

sub onLib()
    if m.lib = invalid then return
    s = m.lib.loadStatus
    print "[ota] loadStatus "; s
    if s = "ready" then
        iniciarApp()
    else if s = "failure" then
        m.idx = m.idx + 1
        carregarProxima()
    end if
end sub

sub iniciarApp()
    tag = m.atual.tag
    app = CreateObject("roSGNode", "SaimoLib:MainScene")
    if app = invalid then
        print "[ota] biblioteca sem SaimoLib:MainScene"
        m.idx = m.idx + 1
        carregarProxima()
        return
    end if
    ' Vigia: conta a tentativa antes de rodar; zera quando passa de 20 s.
    gravarReg("falhas_" + tag, (lerReg("falhas_" + tag).ToInt() + 1).ToStr())

    if m.global.hasField("saimoApp") then
        m.global.saimoApp = app
    else
        m.global.addFields({ saimoApp: app })
    end if
    if not m.global.hasField("saimoOtaTag") then m.global.addFields({ saimoOtaTag: "" })
    m.global.saimoOtaTag = tag

    m.app = app
    app.observeField("sairDoApp", "onSairDoApp")
    m.demora.control = "stop"
    m.top.appendChild(app)
    m.fundo.visible = false
    m.faixa.visible = false
    m.status.text = ""
    m.detalhe.text = ""
    if app.hasField("montado") then app.montado = true
    if m.top.deepLink <> invalid then app.deepLink = m.top.deepLink
    m.estavel.control = "start"
end sub

sub marcarBoa()
    if m.atual = invalid then return
    tag = m.atual.tag
    gravarReg("falhas_" + tag, "0")
    if tag <> "padrao" then
        gravarReg("tag_boa", tag)
        gravarReg("urls_boa", FormatJson(m.atual.urls))
    end if
end sub

' ---------------- ponte com o main.brs oficial ----------------

sub onSairDoApp()
    if m.app <> invalid and m.app.sairDoApp = true then
        marcarBoa()
        m.top.sairDoApp = true
    end if
end sub

sub onDeepLink()
    if m.app <> invalid and m.top.deepLink <> invalid then m.app.deepLink = m.top.deepLink
end sub

sub onMemoriaBaixa()
    if m.app <> invalid then m.app.memoriaBaixa = true
end sub

' ---------------- erro ----------------

sub mostrarErro()
    m.erroNaTela = true
    m.demora.control = "stop"
    m.faixa.visible = true
    m.status.text = "Não deu para baixar o Saimo TV agora."
    m.detalhe.text = "Confira a internet da TV. Aperte OK para tentar de novo ou Voltar para sair." + Chr(10) + "(" + m.tentativas.Count().ToStr() + " endereço(s) tentado(s))"
end sub

function onKeyEvent(key as String, press as Boolean) as Boolean
    if m.app <> invalid then return false
    if not press then return false
    if m.erroNaTela then
        if key = "OK" then
            comecar()
            return true
        else if key = "back" then
            m.top.sairDoApp = true
            return true
        end if
    end if
    return false
end function

' ---------------- registro ----------------

function lerReg(chave as String) as String
    v = m.reg.Read(chave)
    if v = invalid then return ""
    return v
end function

function lerListaReg(chave as String) as Object
    v = lerReg(chave)
    if v = "" then return []
    j = ParseJson(v)
    if j = invalid or Type(j) <> "roArray" then return []
    return j
end function

sub gravarReg(chave as String, valor as String)
    m.reg.Write(chave, valor)
    m.reg.Flush()
end sub
