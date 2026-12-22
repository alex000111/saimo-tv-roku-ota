' ====================================================================
' Saimo TV - Lançador OTA - OtaMetaTask
' Tenta cada endereço do ota.json com tempo limite de 8 s.
' resultado = { ok, tag, versao, urls[], origem }
' ====================================================================

sub init()
    m.top.functionName = "executar"
end sub

sub executar()
    res = { ok: false, tag: "", versao: "", urls: [], origem: "" }
    agora = CreateObject("roDateTime").AsSeconds().ToStr()
    lista = m.top.urls
    if lista = invalid then lista = []
    for each u in lista
        if u <> invalid and u <> "" then
            texto = baixarTexto(u + "?t=" + agora, 8000)
            if texto <> "" then
                j = ParseJson(texto)
                if j <> invalid and Type(j) = "roAssociativeArray" and j.tag <> invalid and j.lib_urls <> invalid then
                    urls = []
                    for each l in j.lib_urls
                        if Type(l) = "roString" or Type(l) = "String" then urls.Push(l)
                    end for
                    if urls.Count() > 0 then
                        res.ok = true
                        res.tag = j.tag
                        if j.versao <> invalid then res.versao = j.versao
                        res.urls = urls
                        res.origem = u
                        exit for
                    end if
                end if
            end if
        end if
    end for
    m.top.resultado = res
end sub

function baixarTexto(url as String, limiteMs as Integer) as String
    porta = CreateObject("roMessagePort")
    ut = CreateObject("roUrlTransfer")
    ut.SetMessagePort(porta)
    ut.SetUrl(url)
    ut.SetCertificatesFile("common:/certs/ca-bundle.crt")
    ut.InitClientCertificates()
    ut.AddHeader("User-Agent", "SaimoTV-Lancador (RokuOS)")
    ut.EnableEncodings(true)
    if not ut.AsyncGetToString() then return ""
    msg = wait(limiteMs, porta)
    if Type(msg) = "roUrlEvent" then
        if msg.GetResponseCode() = 200 then
            s = msg.GetString()
            if s <> invalid then return s
        end if
        return ""
    end if
    ut.AsyncCancel()
    return ""
end function
