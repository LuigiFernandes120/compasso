# Capturas de tela

Feitas com os dados do `seed_demo`, em 1366 px de largura. Para refazer:

```bash
uv run python manage.py seed_demo --reset
uv run python manage.py runserver
uvx --with playwright python scripts/screenshots.py   # noutro terminal; usa o Chrome instalado
```

O Playwright fica fora das dependências do projeto (DA-153). Sem ele, abra cada endereço da tabela e capture à mão. A senha de todas as contas é `compasso-demo-2026`; as contas são `<nome>@demo.compasso.test`.

| Arquivo | Tela | Conta | Tema |
|---|---|---|---|
| `01-inicio.png` | `/` | ana | claro |
| `02-composicoes.png` | `/composicoes/` | ana | claro |
| `03-composicao.png` | Composição "Janela Aberta", aba Resumo | ana | escuro |
| `04-letra.png` | Composição "Farol", aba Letra | ana | claro |
| `05-versoes.png` | "Farol", `versoes/comparar/?a=1&b=2` | ana | claro |
| `06-kanban.png` | `/tarefas/`, botão Kanban | ana | escuro |
| `07-lancamento.png` | Lançamento "Janela Aberta" | ana | claro |
| `08-painel.png` | `/painel/` | ana | claro |
| `09-painel-escuro.png` | `/painel/` | ana | escuro |
| `10-direitos.png` | "Janela Aberta", aba Direitos | ana | claro |
| `11-financeiro.png` | `/financeiro/` | ana | claro |
| `12-calendario.png` | `/calendario/` | ana | claro |
| `13-empresaria.png` | `/gerenciados/` | carla | claro |
| `14-pagina-publica.png` | `/a/ana-ribeiro/` | sem login | claro |
| `15-admin.png` | `/admin/` | admin | claro |
