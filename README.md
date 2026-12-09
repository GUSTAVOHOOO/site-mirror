# Site Mirror: skill do Claude Code para espelhar sites localmente

> Skill do [Claude Code](https://github.com/anthropics/claude-code) que baixa um site (HTML, CSS, JS, imagens e fontes), reescreve os caminhos e deixa a cópia abrindo offline no navegador, para estudo de estrutura e design.

> **Uso responsável.** Espelhar um site é copiar conteúdo que tem dono. Use esta skill só em sites seus, em sites cuja licença ou termos de uso permitam a cópia, ou para estudo pessoal e offline de páginas públicas. Antes de rodar, leia os termos de uso e o `robots.txt` do site. **Os scripts não consultam o `robots.txt`** e se identificam com um User-Agent de navegador comum, então o respeito a essas regras fica por sua conta. Não use em páginas com login, dados pessoais ou conteúdo pago. Não republique o material copiado: textos, imagens, fontes e código continuam protegidos por direitos autorais, e quem os distribui responde por isso. Reduza a carga no servidor alheio (profundidade baixa, `REQUEST_DELAY` maior).

## O que faz

- **Detecta o tipo do site** (estático ou SPA) antes de baixar, para escolher a estratégia.
- **Modo estático** (`requests` e BeautifulSoup): segue links até a profundidade escolhida, baixa os ativos e reescreve URLs absolutas para relativas.
- **Modo Playwright**: para sites renderizados por JavaScript (React, Next.js, Vue), captura o HTML já renderizado num Chromium em segundo plano. É de 5 a 10 vezes mais lento.
- **Extrai design tokens** (cores, tipografia e variáveis CSS) para um `tokens.json`.
- **Isola um componente** por seletor CSS (por exemplo `.navbar`), gerando só o HTML e o CSS dele.
- **Serve o resultado localmente** com `python -m http.server` e **empacota em ZIP**, se pedido.
- **Poupa contexto do modelo:** os scripts imprimem só um bloco `SUMMARY` curto, e a skill instrui o Claude a nunca ler os arquivos baixados.

## Instalação

A skill é uma pasta com `SKILL.md`. Clone-a dentro do diretório de skills do Claude Code (`~/.claude/skills/` no macOS e Linux, `%USERPROFILE%\.claude\skills\` no Windows). Veja a [documentação de skills](https://docs.claude.com/en/docs/claude-code/skills).

```bash
cd ~/.claude/skills
git clone https://github.com/gustavo-mazur/site-mirror.git
pip install requests beautifulsoup4 lxml
# só para sites dinâmicos (SPA):
pip install playwright && playwright install chromium
```

Requer Python 3.9 ou mais novo.

## Como usar

Peça em linguagem natural; o Claude pergunta pasta de saída, profundidade, caminhos a excluir, se segue só a mesma seção e se quer ZIP.

- "baixa esse site para eu estudar: https://exemplo.com"
- "clona só a página, sem seguir links"
- "extrai os design tokens da pasta que você acabou de baixar"
- "isola o componente `.navbar` desse site"

Por baixo, o Claude preenche as constantes do modelo `scripts/mirror_site.py` (ou `mirror_site_playwright.py`), grava `mirror_<slug>.py` e o executa. Não há CLI com argumentos para o espelhamento; `detect_site_type.py`, `extract_tokens.py`, `extract_component.py` e `package_site.py` recebem a URL ou a pasta como argumento.

Saída típica:

```text
exemplo.com/
├── index.html          # página reescrita para caminhos relativos
└── assets/css, js, img # ativos locais
fonts.gstatic.com/      # fontes baixadas
tokens.json             # se você pediu a extração
components/navbar/      # se você pediu o isolamento
```

## Avaliações

[`evals/evals.json`](evals/evals.json) tem 10 casos de teste em linguagem natural (site estático, SPA com Playwright, só uma página, extração de tokens, isolamento de componente e ZIP), com alvos como `quotes.toscrape.com`, `react.dev` e `tailwindcss.com`. O arquivo descreve o comportamento esperado; não registra resultados de execução.

## Quando não usar

- O site exige login, cookies de sessão ou tem proteção contra robôs: a skill não contorna isso.
- Você precisa de arquivamento fiel (use ferramentas próprias para isso) ou de dados estruturados (use a API do serviço, se existir).
- O conteúdo é de terceiros e você pretende reutilizá-lo em outro lugar.

## Licença

O repositório ainda não tem arquivo de licença.
