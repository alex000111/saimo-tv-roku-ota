' ====================================================================
' Saimo TV para Roku - LANÇADOR OTA (saimo-tv-roku-ota)
' Ponto de entrada nativo BrightScript / SceneGraph
' ====================================================================

sub Main(args as Dynamic)
    screen = CreateObject("roSGScreen")
    m.port = CreateObject("roMessagePort")
    screen.SetMessagePort(m.port)

    ' Necessário para receber ECP/deep links enquanto o app já está aberto.
    m.input = CreateObject("roInput")
    if m.input <> invalid then m.input.SetMessagePort(m.port)
    scene = screen.CreateScene("LauncherScene")
    scene.observeField("sairDoApp", m.port)
    screen.Show()

    ' Monitor de memória (recomendado pela certificação): avisa a cena quando a memória aperta.
    m.memoria = CreateObject("roAppMemoryMonitor")
    if m.memoria <> invalid then
        m.memoria.SetMessagePort(m.port)
        m.memoria.EnableMemoryWarningEvent(true)
        print "[memoria] limite "; m.memoria.GetChannelMemoryLimit(); " disponivel "; m.memoria.GetChannelAvailableMemory(); " uso% "; m.memoria.GetMemoryLimitPercent()
    end if
    m.info = CreateObject("roDeviceInfo")
    if m.info <> invalid then
        m.info.SetMessagePort(m.port)
        m.info.EnableLowGeneralMemoryEvent(true)
    end if

    ' Deep link: o nome da chave pode vir em qualquer caixa (contentId/contentid).
    ' A cena faz a leitura case-insensitive e ignora links inválidos.
    if args <> invalid and (args.contentId <> invalid or args.contentid <> invalid) then
        scene.deepLink = { contentId: args.contentId, mediaType: args.mediaType }
    else if args <> invalid then
        scene.deepLink = args
    end if

    while true
        msg = wait(0, m.port)
        msgType = type(msg)

        if msgType = "roSGScreenEvent" then
            if msg.isScreenClosed() then exit while
        else if msgType = "roInputEvent" then
            if msg.IsInput() then
                info = msg.GetInfo()
                ' Deep link com o app aberto (roInput): contentId + mediaType
                if info <> invalid and info.DoesExist("contentId") and info.DoesExist("mediaType") then
                    scene.deepLink = { contentId: info.contentId, mediaType: info.mediaType }
                else if info <> invalid then
                    scene.deepLink = info
                end if
            end if
        else if msgType = "roAppMemoryNotificationEvent" or msgType = "roDeviceInfoEvent" then
            print "[memoria] aviso: "; msg.GetInfo()
            scene.memoriaBaixa = true
        else if msgType = "roSGNodeEvent" then
            if msg.getField() = "sairDoApp" and msg.getData() = true then exit while
        end if
    end while
end sub
