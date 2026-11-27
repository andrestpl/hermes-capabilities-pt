# Capabilities PT — Hermes Desktop

Catálogo de **Skills, Plugins, Conectores e Ferramentas do Hermes em português**, dentro do próprio Hermes Desktop:
mesmo layout da aba Capabilities, descrições traduzidas, prints dos plugins, instalação com um clique,
prompts prontos para instalar no Claude Code / Codex e **favoritos (★)** que ficam salvos.

## Instalar (macOS)

```bash
curl -fsSL https://raw.githubusercontent.com/andrestpl/hermes-capabilities-pt/main/install.sh | bash
```

Depois, no Hermes Desktop: **⌘K → "Reload desktop plugins"**. A página aparece na barra lateral como **Capabilities PT**.

## O que o instalador faz
- copia `plugin.js` para `~/.hermes/desktop-plugins/catalogo-pt/`
- copia o gerador (`build.py`, `shell.html`) para `~/.hermes/catalogo-pt/`
- baixa os dados e prints e salva na pasta de dados do plugin (≈70 MB)

Leia os arquivos antes de rodar se preferir — são poucos e sem dependências além do `python3`.

## Atualizar os dados
```bash
python3 ~/.hermes/catalogo-pt/build.py
```
(Opcional: agende no cron do Hermes para rodar todo dia.)

## Notas
- Traduções dos plugins da comunidade são automáticas (Google) e podem ter frases estranhas.
- Plugins de comunidade rodam código de terceiros; a página pede confirmação antes de instalar.
- O plugin só aceita um conjunto fixo de ações do Hermes (listar/instalar/atualizar) e só grava o arquivo `favs.json`.
- Testado apenas no macOS.
