"""
Gera as capturas de tela de `docs/screenshots/` com os dados do `seed_demo`.

O Playwright **não** é dependência do projeto (DA-153). Com o servidor no ar e os dados de
demonstração, rode num ambiente temporário, usando o Chrome já instalado:

    uv run python manage.py seed_demo --reset
    uv run python manage.py runserver
    uvx --with playwright python scripts/screenshots.py            # noutro terminal

Opções: `--base` (endereço do servidor) e nomes de telas, para refazer só algumas. A lista das
telas está em `docs/screenshots/LEIA-ME.md`.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
# Só vale para a base local de demonstração; o README também a mostra.
PASSWORD = "compasso-demo-2026"
WIDTH = 1366


@dataclass(frozen=True)
class Screen:
    name: str
    path: str
    user: str | None = "ana"
    theme: str = "light"
    # Texto de um link da lista em `path`: abre o item sem depender do id, que muda a cada carga.
    link: str = ""
    # Continuação do endereço do item aberto (ex.: "aba/letra/").
    then: str = ""
    # Seletor de um botão a apertar antes da foto.
    click: str = ""
    height: int = 860


SCREENS = (
    Screen("01-inicio", "/"),
    Screen("02-composicoes", "/composicoes/"),
    Screen("03-composicao", "/composicoes/", link="Janela Aberta", theme="dark"),
    Screen("04-letra", "/composicoes/", link="Farol", then="aba/letra/"),
    Screen("05-versoes", "/composicoes/", link="Farol", then="versoes/comparar/?a=1&b=2"),
    Screen("06-kanban", "/tarefas/", theme="dark", click="[data-task-view=kanban]"),
    Screen("07-lancamento", "/lancamentos/", link="Janela Aberta"),
    Screen("08-painel", "/painel/", height=1500),
    Screen("09-painel-escuro", "/painel/", theme="dark", height=1500),
    Screen("10-direitos", "/composicoes/", link="Janela Aberta", then="aba/direitos/"),
    Screen("11-financeiro", "/financeiro/"),
    Screen("12-calendario", "/calendario/"),
    Screen("13-empresaria", "/gerenciados/", user="carla"),
    Screen("14-pagina-publica", "/a/ana-ribeiro/", user=None),
    Screen("15-admin", "/admin/", user="admin"),
)


def login(page, base: str, user: str) -> None:
    page.goto(f"{base}/conta/entrar/")
    page.fill("[name=email]", f"{user}@demo.compasso.test")
    page.fill("[name=password]", PASSWORD)
    page.click("form button[type=submit]")
    page.wait_for_url(lambda url: "/entrar/" not in url)


def capture(page, base: str, screen: Screen) -> Path:
    page.set_viewport_size({"width": WIDTH, "height": screen.height})
    page.goto(base + screen.path)
    if screen.link:
        item = page.locator("main a", has_text=screen.link).first.get_attribute("href")
        page.goto(base + item + screen.then)
    page.wait_for_load_state("networkidle")
    if screen.click:
        page.click(screen.click)
    page.wait_for_timeout(700)  # animação dos gráficos
    target = TARGET / f"{screen.name}.png"
    page.screenshot(path=target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera as capturas de tela da documentação.")
    parser.add_argument("names", nargs="*", help="só estas telas (ex.: 08-painel)")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    options = parser.parse_args()
    unknown = set(options.names) - {screen.name for screen in SCREENS}
    if unknown:
        parser.error(f"tela desconhecida: {', '.join(sorted(unknown))}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright não encontrado: veja como rodar no começo deste arquivo.")
        return 1

    screens = [s for s in SCREENS if not options.names or s.name in options.names]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for user, theme in sorted({(s.user or "", s.theme) for s in screens}):
            context = browser.new_context(color_scheme=theme, locale="pt-BR")
            page = context.new_page()
            if user:
                login(page, options.base, user)
            for screen in screens:
                if (screen.user or "", screen.theme) == (user, theme):
                    print(capture(page, options.base, screen).name)
            context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
