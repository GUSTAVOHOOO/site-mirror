# 🌐 Site Mirror Skill para Claude Code

Transforme qualquer site em uma sala de aula local. Baixe HTML, CSS, JS e ativos de design para estudar, dissecar e aprender com aplicações reais diretamente no seu editor.

---

## 🚀 O que é o Site Mirror?

O **Site Mirror** é uma skill avançada para o [Claude Code](https://github.com/google-gemini/gemini-cli) que permite clonar sites inteiros ou páginas específicas para o seu computador. 

Diferente de um "salvar página" comum, esta skill reescreve todos os caminhos de arquivos para que o site funcione **100% offline**, organiza os ativos (imagens, fontes, scripts) de forma estruturada e oferece ferramentas de análise profunda para desenvolvedores e designers.

### ✨ Principais Funcionalidades

- **🕵️ Detecção Inteligente:** Identifica automaticamente se um site é estático ou uma SPA (React, Next.js, Vue) para escolher a melhor estratégia de download.
- **🎭 Modo Playwright:** Captura sites dinâmicos renderizando o JavaScript em um navegador real em segundo plano.
- **🎨 Design Token Extractor:** Varre o CSS e gera um mapa de cores, tipografia e variáveis (Custom Properties) em JSON.
- **📦 Isolamento de Componentes:** Extrai apenas o HTML e o CSS de um elemento específico (ex: um Navbar ou Hero) para estudo isolado.
- **🔌 Offline-Ready:** Fontes (incluindo Google Fonts) e imagens são baixadas e vinculadas localmente.

---

## 🛠️ Como Funciona o Fluxo

1. **Detecção:** A skill verifica a arquitetura do site alvo.
2. **Download:** O scraper percorre os links (com profundidade configurável) e baixa tudo o que é necessário.
3. **Reescrita:** Paths absolutos são convertidos em relativos, garantindo que o `index.html` abra perfeitamente no seu browser.
4. **Análise (Opcional):** Você pode pedir para extrair o "Design System" do site ou componentes específicos.
5. **Preview:** Servidor HTTP integrado para visualizar o resultado sem problemas de permissão local.

---

## 📦 Requisitos

- **Python 3.9+** instalado.
- **Dependências base:**
  ```bash
  pip install requests beautifulsoup4 lxml
  ```
- **Para sites dinâmicos (SPA):**
  ```bash
  pip install playwright
  playwright install chromium
  ```

---

## ⚙️ Instalação

A skill deve ser colocada na pasta de extensões do Claude Code:

- **Windows:** `%USERPROFILE%\.claude\skills\`
- **macOS / Linux:** `~/.claude/skills/`

```bash
# Exemplo de instalação via Git
cd ~/.claude/skills
git clone https://github.com/seu-usuario/site-mirror
```

---

## ⌨️ Como Usar no Claude Code

Basta digitar comandos naturais para o Claude. Ele guiará você pelas opções de configuração.

### Exemplos de Comandos:

- `"baixa esse site para eu estudar: https://exemplo.com"`
- `"clona a documentação do Tailwind offline"`
- `"extrai os design tokens da pasta que você acabou de baixar"`
- `"isole o componente .navbar desse site"`

### Parâmetros Configuráveis:
Ao iniciar, o Claude perguntará (ou usará padrões):
- **Profundidade (Depth):** Quantos níveis de links seguir (0 = apenas a página atual).
- **Exclusões:** Padrões de URL para ignorar (ex: `/blog`, `/admin`).
- **Mesma Seção:** Restringir o download a uma subpasta específica (ex: `/docs/`).

---

## 📂 Estrutura Gerada

A skill organiza os arquivos de forma limpa e profissional:

```text
projeto-exemplo/
├── exemplo.com/
│   ├── index.html          # Página inicial reescrita
│   └── assets/
│       ├── css/            # Estilos com URLs locais
│       ├── js/             # Scripts
│       └── img/            # Imagens otimizadas
├── fonts.gstatic.com/      # Fontes baixadas automaticamente
├── tokens.json             # Extração de cores e fontes
└── components/             # Componentes isolados para estudo
    └── navbar/
        ├── component.html
        └── component.css
```

---

## 🧪 Validado e Testado

A skill passou por uma bateria de **26 testes de estresse** cobrindo diferentes arquiteturas web:

| Alvo | Tipo Detectado | Status |
|---|---|---|
| `quotes.toscrape.com` | Estático | ✅ Sucesso total |
| `react.dev` | SPA (Next.js) | ✅ Capturado via Playwright |
| `tailwindcss.com` | SPA | ✅ Design Tokens extraídos |

---

## 🛡️ Regras de Segurança e Contexto

Esta skill foi desenhada para ser **eficiente em tokens**. Ela processa gigabytes de arquivos em disco, mas reporta ao Claude apenas resumos estruturados (`SUMMARY`), evitando que a janela de contexto do chat seja inundada por código desnecessário.

---

## 🤝 Contribuindo

Ideias para novos scripts de análise (Acessibilidade, SEO, Performance) são muito bem-vindas! 

**Licença:** MIT — Feito para a comunidade de desenvolvedores.
