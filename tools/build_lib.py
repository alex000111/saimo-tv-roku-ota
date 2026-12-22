#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Saimo TV Roku OTA - gerador da biblioteca (Component Library).

Pega o SaimoTV-Roku.zip OFICIAL, confere o SHA-256 publicado pelo Saimo e o
transforma numa Component Library que o canal lançador baixa ao abrir.

Adaptações (genéricas, por regex, para sobreviver a versões novas):
  1. MainScene deixa de ser Scene e vira Group (só o lançador pode ter a Scene).
  2. O init() do MainScene só roda depois de a cena estar dentro do lançador
     (campo "montado"), senão o setFocus da primeira tela se perde.
  3. Campos de Scene usados pelo MainScene (dialog, signalBeacon, fundo) passam a
     apontar para a Scene de verdade (m.top.getScene()).
  4. As outras telas que usavam m.top.getScene().X (brilho etc.) passam a usar
     m.global.saimoApp.X (o nó do app), exceto campos de Scene (dialog etc.).
  5. pkg:/ -> libpkg:/ (código, componentes e imagens vêm da biblioteca);
     as fontes continuam em pkg:/ porque o lançador já as traz.
  6. roAppInfo.GetVersion() -> versão da biblioteca (a do lançador não muda).
  7. "Procurar atualização" passa a conferir o ota.json deste repositório, e o
     aviso "não se atualiza sozinho" é trocado.

Uso:
  python3 tools/build_lib.py --out out [--zip arquivo.zip] [--rev 1]
Sai com código 0 e grava out/saimo-lib.zip + out/build-info.json.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

REPO = os.environ.get("GITHUB_REPOSITORY", "alex000111/saimo-tv-roku-ota")
VERSAO_URL = "https://github.com/SaimoTV/saimo-downloads/releases/latest/download/versao.json"
LIB_NAME = "SaimoLib"
OTA_META_RAW = "https://raw.githubusercontent.com/%s/dist/ota.json" % REPO

# Campos de Group/Node que podem aparecer como m.top.X no MainScene.
GROUP_FIELDS = {
    "id", "focusable", "focusedChild", "change", "visible", "opacity", "translation",
    "rotation", "scale", "scaleRotateCenter", "childRenderOrder", "inheritParentTransform",
    "inheritParentOpacity", "clippingRect", "renderPass", "muteAudioGuide",
    "enableRenderTracking", "renderTracking",
}
SCENE_ONLY = {"dialog", "signalBeacon", "backgroundColor", "backgroundUri", "backExitsScene",
              "currentDesignResolution", "palette", "limitBackground"}

avisos = []


def log(msg):
    print("[build-lib] " + msg, flush=True)


def aviso(msg):
    avisos.append(msg)
    log("AVISO: " + msg)


class BuildError(Exception):
    pass


def baixar(url, destino=None):
    req = urllib.request.Request(url, headers={"User-Agent": "saimo-roku-ota"})
    with urllib.request.urlopen(req, timeout=120) as r:
        dados = r.read()
    if destino:
        with open(destino, "wb") as f:
            f.write(dados)
    return dados


def ler(p):
    with open(p, "r", encoding="utf-8", errors="surrogateescape") as f:
        return f.read()


def gravar(p, s):
    with open(p, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(s)


def arquivos_texto(raiz):
    for base, _, nomes in os.walk(raiz):
        for n in nomes:
            if n.lower().endswith((".brs", ".xml", ".json")):
                yield os.path.join(base, n)


def ler_manifest(p):
    d = {}
    for linha in ler(p).splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        d[k.strip()] = v.strip()
    return d


# --------------------------------------------------------------------------
# Transformações
# --------------------------------------------------------------------------

def scripts_do_xml(raiz, xml_path):
    """Arquivos .brs incluídos por um componente XML (pkg:/ ou relativos)."""
    txt = ler(xml_path)
    saida = []
    for uri in re.findall(r'<script[^>]*uri="([^"]+)"', txt):
        if uri.startswith("pkg:/"):
            p = os.path.join(raiz, uri[len("pkg:/"):])
        else:
            p = os.path.normpath(os.path.join(os.path.dirname(xml_path), uri))
        if os.path.isfile(p):
            saida.append(p)
    return saida


def adaptar_mainscene(raiz):
    xml_p = os.path.join(raiz, "components", "MainScene.xml")
    brs_p = os.path.join(raiz, "components", "MainScene.brs")
    if not os.path.isfile(xml_p) or not os.path.isfile(brs_p):
        raise BuildError("MainScene.xml/MainScene.brs não encontrados")

    x = ler(xml_p)
    x2, n = re.subn(r'(<component\s+name="MainScene"\s+extends=")Scene(")', r"\1Group\2", x)
    if n != 1:
        raise BuildError('MainScene não declara extends="Scene" do jeito esperado')
    if "<interface>" in x2:
        x2 = x2.replace("<interface>",
                        '<interface>\n    <!-- OTA Roku: o lançador liga isto depois de pôr o app na tela -->\n'
                        '    <field id="montado" type="boolean" onChange="saimoMontado" />', 1)
    else:
        x2 = re.sub(r'(<component[^>]*>)',
                    r'\1\n  <interface>\n    <field id="montado" type="boolean" onChange="saimoMontado" />\n  </interface>',
                    x2, count=1)
    gravar(xml_p, x2)

    b = ler(brs_p)
    b2, n = re.subn(r'(?im)^(\s*)sub\s+init\s*\(\s*\)', r"\1sub saimoIniciar()", b)
    if n != 1:
        raise BuildError("sub init() do MainScene não encontrado (achou %d)" % n)
    b2 += ("\n\n' ==== OTA Roku (saimo-tv-roku-ota) ====\n"
           "' O init de verdade só roda quando o lançador já pôs o app na tela.\n"
           "sub init()\nend sub\n\n"
           "sub saimoMontado()\n"
           "    if m.saimoIniciado = true then return\n"
           "    m.saimoIniciado = true\n"
           "    saimoIniciar()\n"
           "end sub\n")
    gravar(brs_p, b2)

    # Campos de Scene no MainScene e nos scripts que ele inclui -> Scene real.
    scripts = scripts_do_xml(raiz, xml_p)
    interface = set(re.findall(r'<field\s+id="([^"]+)"', ler(xml_p)))
    estranhos = set()
    for sp in scripts:
        s = ler(sp)
        s2 = re.sub(r'\bm\.top\.(%s)\b' % "|".join(sorted(SCENE_ONLY)), r"m.top.getScene().\1", s)
        for campo in re.findall(r'\bm\.top\.([A-Za-z_]\w*)\b(?!\s*\()', s2):
            if campo not in GROUP_FIELDS and campo not in interface:
                estranhos.add(campo)
        if s2 != s:
            gravar(sp, s2)
    if estranhos:
        aviso("MainScene lê m.top.%s (não é campo de Group nem da interface)" % ", m.top.".join(sorted(estranhos)))
    log("MainScene -> Group, init adiado, %d scripts revisados" % len(scripts))


def adaptar_getscene(raiz):
    total = 0
    for p in arquivos_texto(raiz):
        if not p.endswith(".brs"):
            continue
        s = ler(p)
        s2, n = re.subn(r'\bm\.top\.getScene\(\)\.(?!(?:%s)\b)' % "|".join(sorted(SCENE_ONLY)), "m.global.saimoApp.", s)
        if n:
            total += n
            gravar(p, s2)
    log("getScene().X -> m.global.saimoApp.X: %d trocas" % total)


def adaptar_caminhos(raiz):
    total = 0
    for p in arquivos_texto(raiz):
        s = ler(p)
        s2, n = re.subn(r'\bpkg:/(?!fonts/)', "libpkg:/", s)
        if n:
            total += n
            gravar(p, s2)
    log("pkg:/ -> libpkg:/: %d trocas (fontes ficam no lançador)" % total)
    return total


def adaptar_versao(raiz, versao):
    total = 0
    lit = '"%s"' % versao
    for p in arquivos_texto(raiz):
        if not p.endswith(".brs"):
            continue
        s = ler(p)
        n_total = 0
        s, n = re.subn(r'CreateObject\(\s*"roAppInfo"\s*\)\.GetVersion\(\)', lit, s, flags=re.I)
        n_total += n
        for var in set(re.findall(r'\b(\w+)\s*=\s*CreateObject\(\s*"roAppInfo"\s*\)', s, flags=re.I)):
            s, n = re.subn(r'\b%s\.GetVersion\(\)' % re.escape(var), lit, s)
            n_total += n
        if n_total:
            total += n_total
            gravar(p, s)
    if total == 0:
        aviso("nenhum roAppInfo.GetVersion() encontrado (versão exibida pode ser a do lançador)")
    log("GetVersion() -> %s: %d trocas" % (lit, total))


def adaptar_aviso_atualizacao(raiz):
    vt = os.path.join(raiz, "components", "tasks", "VersaoTask.brs")
    if os.path.isfile(vt):
        s = ler(vt)
        s2, n = re.subn(r'SetUrl\(\s*"https://api\.github\.com/repos/SaimoTV/saimo-downloads/releases/latest"\s*\)',
                        'SetUrl("%s")' % OTA_META_RAW, s)
        if n:
            gravar(vt, s2)
            log("VersaoTask agora confere o ota.json deste repositório")
        else:
            aviso("URL do VersaoTask mudou; o aviso de versão pode citar a versão oficial")
    else:
        aviso("VersaoTask.brs não existe mais")

    novo = ("Você tem a \" + atual + \". Esta TV usa o lançador com atualização automática: "
            "a versão nova entra sozinha na próxima vez que você abrir o Saimo TV.")
    achou = False
    for p in arquivos_texto(raiz):
        if not p.endswith(".brs"):
            continue
        s = ler(p)
        s2, n = re.subn(r'Você tem a " \+ atual \+ "\. O canal instalado pelo modo desenvolvedor não se atualiza sozinho:[^"]*',
                        novo, s)
        if n:
            achou = True
            gravar(p, s2)
    if not achou:
        aviso("texto 'não se atualiza sozinho' não encontrado (só cosmético)")


def montar_manifest(raiz, oficial):
    linhas = [
        "# Saimo TV - biblioteca OTA (gerada por saimo-tv-roku-ota)",
        "title=Saimo TV (biblioteca)",
        "major_version=%s" % oficial.get("major_version", "0"),
        "minor_version=%s" % oficial.get("minor_version", "0"),
        "build_version=%s" % oficial.get("build_version", "0"),
        "ui_resolutions=%s" % oficial.get("ui_resolutions", "fhd"),
        "rsg_version=%s" % oficial.get("rsg_version", "1.3"),
        "sg_component_libs_provided=%s" % LIB_NAME,
    ]
    gravar(os.path.join(raiz, "manifest"), "\n".join(linhas) + "\n")


# --------------------------------------------------------------------------
# Portão de qualidade
# --------------------------------------------------------------------------

def verificar(raiz, fontes_lancador):
    erros = []
    for p in arquivos_texto(raiz):
        rel = os.path.relpath(p, raiz)
        s = ler(p)
        if p.endswith(".xml"):
            try:
                ET.fromstring(s.encode("utf-8", "surrogateescape"))
            except ET.ParseError as e:
                erros.append("XML inválido %s: %s" % (rel, e))
        for m_ in re.finditer(r'\bpkg:/(?!fonts/)', s):
            erros.append("sobrou pkg:/ em %s" % rel)
            break
        for m_ in re.finditer(r'libpkg:/([\w./\-]+\.(?:brs|xml))', s):
            alvo = os.path.join(raiz, m_.group(1))
            if not os.path.isfile(alvo):
                erros.append("%s aponta para arquivo que não existe: %s" % (rel, m_.group(1)))
        if p.endswith(".brs"):
            for m_ in re.finditer(r'\bgetScene\(\)\.(\w+)', s):
                if m_.group(1) not in SCENE_ONLY:
                    erros.append("getScene().%s sobrou em %s" % (m_.group(1), rel))
    ms = ler(os.path.join(raiz, "components", "MainScene.xml"))
    if 'extends="Group"' not in ms or 'id="montado"' not in ms:
        erros.append("MainScene.xml não ficou como Group com campo montado")
    mb = ler(os.path.join(raiz, "components", "MainScene.brs"))
    if re.search(r'\bm\.top\.dialog\b', mb):
        erros.append("m.top.dialog sobrou no MainScene.brs")
    if len(re.findall(r'(?im)^\s*sub\s+init\s*\(', mb)) != 1 or "sub saimoIniciar()" not in mb:
        erros.append("init adiado não ficou certo no MainScene.brs")
    # Fontes usadas precisam existir no lançador.
    usadas = set()
    for p in arquivos_texto(raiz):
        usadas.update(re.findall(r'pkg:/fonts/([\w.\-]+\.(?:ttf|otf))\b', ler(p)))
    faltando = usadas - set(fontes_lancador)
    if faltando:
        erros.append("fontes que o lançador não tem: %s (atualize launcher/fonts)" % ", ".join(sorted(faltando)))
    return erros


# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--zip", help="usar um SaimoTV-Roku.zip local em vez de baixar")
    ap.add_argument("--rev", default="1", help="revisão do build para a mesma versão oficial")
    ap.add_argument("--launcher-fonts", default=os.path.join(os.path.dirname(__file__), "..", "launcher", "fonts"))
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    info_oficial = {}
    if a.zip:
        dados = open(a.zip, "rb").read()
    else:
        info = json.loads(baixar(VERSAO_URL).decode("utf-8"))
        roku = (info.get("arquivos") or {}).get("roku")
        if not roku or not roku.get("url"):
            raise BuildError("versao.json não tem o pacote do Roku")
        log("versão oficial %s: %s" % (info.get("versao"), roku["url"]))
        dados = baixar(roku["url"])
        sha = hashlib.sha256(dados).hexdigest()
        if roku.get("sha256") and roku["sha256"].lower() != sha:
            raise BuildError("SHA-256 do zip oficial não confere (%s != %s)" % (sha, roku["sha256"]))
        log("SHA-256 oficial confere")
        info_oficial = {"versao": info.get("versao"), "tag": info.get("tag"),
                        "url": roku["url"], "sha256": sha, "publicadoEm": info.get("publicadoEm")}

    tmp = tempfile.mkdtemp(prefix="saimo-roku-")
    raiz = os.path.join(tmp, "lib")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        for nome in z.namelist():
            destino = os.path.normpath(os.path.join(raiz, nome))
            if not destino.startswith(raiz):
                raise BuildError("caminho suspeito no zip: %s" % nome)
        z.extractall(raiz)
    # Cópia intacta do oficial, para o robô comparar o verificador (bsc) antes/depois.
    shutil.copytree(raiz, os.path.join(a.out, "oficial-src"), dirs_exist_ok=True)
    oficial = ler_manifest(os.path.join(raiz, "manifest"))
    versao = "%s.%s.%s" % (oficial.get("major_version"), oficial.get("minor_version"), oficial.get("build_version"))
    log("manifest oficial: Saimo TV %s" % versao)

    # Fontes: o lançador traz as fontes; a biblioteca não precisa delas.
    shutil.rmtree(os.path.join(raiz, "fonts"), ignore_errors=True)
    # O main.brs do app não roda dentro de biblioteca.
    main_brs = os.path.join(raiz, "source", "main.brs")
    if os.path.isfile(main_brs):
        os.remove(main_brs)

    adaptar_mainscene(raiz)
    adaptar_getscene(raiz)
    adaptar_caminhos(raiz)
    adaptar_versao(raiz, versao)
    adaptar_aviso_atualizacao(raiz)
    montar_manifest(raiz, oficial)

    fontes = os.listdir(a.launcher_fonts) if os.path.isdir(a.launcher_fonts) else []
    erros = verificar(raiz, fontes)
    if erros:
        for e in erros[:40]:
            log("ERRO: " + e)
        raise BuildError("%d problema(s) no portão de qualidade" % len(erros))
    log("portão de qualidade: ok")

    saida = os.path.join(a.out, "saimo-lib.zip")
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _, nomes in os.walk(raiz):
            for n in sorted(nomes):
                p = os.path.join(base, n)
                z.write(p, os.path.relpath(p, raiz))
    sha_lib = hashlib.sha256(open(saida, "rb").read()).hexdigest()
    shutil.copytree(raiz, os.path.join(a.out, "lib-src"), dirs_exist_ok=True)

    build = {
        "versao": versao,
        "rev": int(a.rev),
        "tag": "lib-v%s-r%s" % (versao, a.rev),
        "sha256": sha_lib,
        "bytes": os.path.getsize(saida),
        "oficial": info_oficial,
        "avisos": avisos,
    }
    gravar(os.path.join(a.out, "build-info.json"), json.dumps(build, indent=2, ensure_ascii=False) + "\n")
    log("pronto: %s (%d bytes) tag %s" % (saida, build["bytes"], build["tag"]))
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except BuildError as e:
        log("FALHOU: %s" % e)
        sys.exit(2)
