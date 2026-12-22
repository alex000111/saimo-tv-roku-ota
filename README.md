# Saimo TV no Roku, com atualização automática

O canal do Saimo TV instalado pelo **modo desenvolvedor** do Roku não se atualiza sozinho: a cada versão nova, seria preciso baixar o pacote e reinstalar pelo navegador.

Este repositório resolve isso com duas peças:

1. **Lançador** (`launcher/`): um canal pequeno, instalado **uma única vez**. Ele tem o ícone, a tela de abertura e as fontes. Ao abrir, baixa o Saimo TV mais novo da internet e o põe na tela.
2. **Robô** (`.github/workflows/auto-update-roku.yml`): a cada 2 horas confere se o Saimo publicou versão nova para Roku. Quando publica, ele:
   - baixa o `SaimoTV-Roku.zip` oficial e confere o SHA-256;
   - converte o pacote em **Component Library** (recurso oficial do Roku);
   - roda o portão de qualidade;
   - publica o resultado na branch `dist`.

O app é o oficial do Saimo, com o mínimo de ajustes necessários para rodar dentro do lançador. Os ajustes de navegador que fizemos para a LG não se aplicam aqui, porque o Roku usa um app nativo.

## Como funciona na TV

```
Abrir "Saimo TV" ─► lê ota.json (GitHub) ─► baixa saimo-lib.zip da versão nova
                                              │
             falhou? tenta o espelho (jsDelivr) e depois a última versão boa
                                              │
                         põe o Saimo na tela ◄┘
```

- **Versão boa:** quando uma versão roda por 20 segundos, ou é fechada normalmente, ela passa a ser a "versão boa" desta TV.
- **Volta automática:** se uma versão nova fechar sozinha duas vezes logo ao abrir, a próxima abertura usa a versão boa. Na abertura seguinte, a nova é tentada de novo.
- **Dados preservados:** favoritos, listas, perfis e configurações ficam no próprio aparelho e continuam valendo.

## Instalação (uma vez só)

1. Ative o **modo desenvolvedor** no Roku: Home 3×, Cima 2×, Direita, Esquerda, Direita, Esquerda, Direita. Anote o IP e crie a senha.
2. Baixe o lançador:
   https://raw.githubusercontent.com/alex000111/saimo-tv-roku-ota/dist/SaimoTV-Roku-Lancador.zip
3. No computador, na mesma rede, abra `http://IP-DO-ROKU` no navegador. Entre com o usuário `rokudev` e a senha que você criou.
4. Em **Upload**, escolha o zip e clique em **Replace** (ou **Install**).
5. O Saimo TV abre sozinho. A partir daqui, é só usar.

## O que o robô ajusta no pacote oficial

Ver `tools/build_lib.py`. Em resumo:

- `MainScene` deixa de ser Scene e vira Group, porque só o lançador pode ter a Scene.
- O `init()` do app passa a rodar só depois de o app estar na tela. Sem isso, o foco da primeira tela se perderia.
- Os campos de Scene que o app usa (`dialog`, `signalBeacon`, cor e imagem de fundo) passam a apontar para a Scene do lançador.
- `pkg:/` vira `libpkg:/`. As fontes continuam no lançador.
- A versão exibida em Ajustes passa a ser a da biblioteca, e não a do lançador.
- "Procurar atualização" passa a conferir este repositório e explica que a atualização agora é automática.

O **portão de qualidade** barra a publicação quando:

- algum XML está inválido;
- sobrou algum caminho `pkg:/`;
- um script aponta para um arquivo que não existe;
- o verificador BrightScript (`bsc`) encontra erros que não existiam no pacote oficial.

Quando o robô falha, o GitHub manda e-mail e a TV continua usando a última versão publicada.

## Rodar o robô na mão

Abra **Actions → Robô Roku (Saimo TV OTA) → Run workflow**. Marque **forcar** para gerar de novo mesmo sem versão nova.
