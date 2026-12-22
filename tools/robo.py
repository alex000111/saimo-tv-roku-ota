#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ajudante do robô (GitHub Actions).

  robo.py decidir --atual dist-ota.json [--forcar]
      Escreve em $GITHUB_OUTPUT: construir=true/false, rev=N, versao_oficial=X
  robo.py bsc --oficial out/oficial-src --lib out/lib-src --lancador launcher
      Roda o verificador BrightScript (bsc) e falha se a biblioteca tiver mais
      erros que o pacote oficial, ou se o lançador tiver qualquer erro.
  robo.py ota --build out/build-info.json --saida out/ota.json
      Gera o ota.json que o lançador lê.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "alex000111/saimo-tv-roku-ota")
VERSAO_URL = "https://github.com/SaimoTV/saimo-downloads/releases/latest/download/versao.json"


def saida(k, v):
    print("%s=%s" % (k, v))
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as f:
            f.write("%s=%s\n" % (k, v))


def versao_oficial_roku():
    req = urllib.request.Request(VERSAO_URL, headers={"User-Agent": "saimo-roku-ota"})
    with urllib.request.urlopen(req, timeout=60) as r:
        info = json.loads(r.read().decode("utf-8"))
    roku = (info.get("arquivos") or {}).get("roku") or {}
    m = re.search(r"v?(\d+\.\d+\.\d+)", roku.get("url", "")) or re.search(r"(\d+\.\d+\.\d+)", info.get("versao", ""))
    return info.get("versao"), roku


def decidir(a):
    atual = {}
    if a.atual and os.path.isfile(a.atual):
        try:
            atual = json.load(open(a.atual))
        except ValueError:
            atual = {}
    versao, roku = versao_oficial_roku()
    if not roku.get("url"):
        print("versao.json oficial não tem pacote Roku; nada a fazer")
        saida("construir", "false")
        return
    publicada = atual.get("versao")
    sha_pub = (atual.get("oficial") or {}).get("sha256")
    mudou = (publicada != versao) or (roku.get("sha256") and roku.get("sha256") != sha_pub)
    construir = bool(mudou or a.forcar)
    rev = 1
    if publicada == versao:
        rev = int(atual.get("rev", 0)) + 1
    print("oficial %s | publicada %s | mudou=%s forcar=%s" % (versao, publicada, mudou, a.forcar))
    saida("construir", "true" if construir else "false")
    saida("rev", str(rev))
    saida("versao_oficial", versao or "")


def contar_erros(pasta):
    p = subprocess.run(["bsc", "--rootDir", pasta, "--createPackage", "false"],
                       capture_output=True, text=True)
    texto = re.sub(r"\x1b\[[0-9;]*m", "", p.stdout + p.stderr)
    erros = re.findall(r"^(\S+:\d+:\d+) - error (BS\d+): (.*)$", texto, flags=re.M)
    return erros


def bsc(a):
    of = contar_erros(a.oficial)
    lib = contar_erros(a.lib)
    lan = contar_erros(a.lancador)
    print("bsc: oficial %d erro(s), biblioteca %d, lançador %d" % (len(of), len(lib), len(lan)))
    for e in lan:
        print("  lançador: %s %s %s" % e)
    assinatura = lambda e: (e[1], e[2])
    novos = [e for e in lib if assinatura(e) not in set(map(assinatura, of))]
    for e in novos[:30]:
        print("  NOVO na biblioteca: %s %s %s" % e)
    if lan or len(lib) > len(of) or novos:
        print("FALHOU: a conversão introduziu erros de BrightScript")
        sys.exit(3)
    print("bsc: ok (a conversão não criou erros)")


def ota(a):
    b = json.load(open(a.build))
    tag = b["tag"]
    raw = "https://raw.githubusercontent.com/%s/%s/saimo-lib.zip" % (REPO, tag)
    cdn = "https://cdn.jsdelivr.net/gh/%s@%s/saimo-lib.zip" % (REPO, tag)
    doc = {
        "versao": b["versao"],
        "rev": b["rev"],
        "tag": tag,
        "tag_name": "v" + b["versao"],
        "lib_urls": [raw, cdn],
        "sha256": b["sha256"],
        "bytes": b["bytes"],
        "publicadoEm": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "oficial": b.get("oficial", {}),
        "avisos": b.get("avisos", []),
        "lancador": "https://raw.githubusercontent.com/%s/dist/SaimoTV-Roku-Lancador.zip" % REPO,
    }
    with open(a.saida, "w") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(doc, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decidir")
    d.add_argument("--atual")
    d.add_argument("--forcar", action="store_true")
    d.set_defaults(f=decidir)
    b = sub.add_parser("bsc")
    b.add_argument("--oficial", required=True)
    b.add_argument("--lib", required=True)
    b.add_argument("--lancador", required=True)
    b.set_defaults(f=bsc)
    o = sub.add_parser("ota")
    o.add_argument("--build", required=True)
    o.add_argument("--saida", required=True)
    o.set_defaults(f=ota)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
