# Bibliotecas de terceiros (static/vendor/)

Arquivos copiados **sem modificação** dos pacotes oficiais publicados no registro npm
(tarball de cada versão). Nada é carregado de CDN: o navegador só busca arquivos locais.
Os mapas de código (`*.map`) acompanham os arquivos que os referenciam, para as ferramentas
do navegador não pedirem arquivos inexistentes.

Para conferir a integridade: `sha256sum -c` com as linhas da tabela, ou o teste
`apps/core/tests/test_vendor.py`, que recalcula os hashes desta tabela.

| Biblioteca | Versão | Origem (tarball) | Arquivo do pacote |
|---|---|---|---|
| Bootstrap | 5.3.9 | https://registry.npmjs.org/bootstrap/-/bootstrap-5.3.9.tgz | `dist/css`, `dist/js` |
| Bootstrap Icons | 1.13.2 | https://registry.npmjs.org/bootstrap-icons/-/bootstrap-icons-1.13.2.tgz | `font/` |
| HTMX | 2.0.11 | https://registry.npmjs.org/htmx.org/-/htmx.org-2.0.11.tgz | `dist/htmx.min.js` |
| Chart.js | 4.6.3 | https://registry.npmjs.org/chart.js/-/chart.js-4.6.3.tgz | `dist/chart.umd.min.js` |
| SortableJS | 1.15.7 | https://registry.npmjs.org/sortablejs/-/sortablejs-1.15.7.tgz | `Sortable.min.js` |

## SHA-256 de cada arquivo

| Arquivo | SHA-256 |
|---|---|
| `bootstrap/bootstrap.bundle.min.js` | `4ad2ad30a7df1fa0a615c4cfeb1aeffbe92019a8dff0262c99464acbd56dca5c` |
| `bootstrap/bootstrap.bundle.min.js.map` | `b42b15c99f0aa4a8ab19ff5c865114bc3be412f00e458314e742554f7a835b5f` |
| `bootstrap/bootstrap.min.css` | `9caac977a0af0c2229abd397eee3345899c4020da2a1a0b711c1cc543fe3719d` |
| `bootstrap/bootstrap.min.css.map` | `18f584922933e424f32ec9484c9b4acdfda2706d303c6ed1bdf2db1bf0ab7ad3` |
| `bootstrap-icons/bootstrap-icons.min.css` | `79c99c1a1e0e937f808a58165728b7ed00800f02ef5efcfcd10dfe71464e675d` |
| `bootstrap-icons/fonts/bootstrap-icons.woff` | `24929e8a44da027588f833d4e82240ee734bd65bf962b08b0545af58a9ce80fa` |
| `bootstrap-icons/fonts/bootstrap-icons.woff2` | `2b7689746f87e0beeae25338bc021dd2515c2f6f003f3d3d064d878d380b2150` |
| `chartjs/chart.umd.min.js` | `aa7281a46b2bee72d57d87f710ff7d4e085b6c44681b0eb79556dd2513c96ea8` |
| `chartjs/chart.umd.min.js.map` | `25a50f612dea63c73481a30eeda2c98c3f80eeafd4c31a8a0c99b2dc0679ac7a` |
| `htmx/htmx.min.js` | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |
| `sortablejs/Sortable.min.js` | `bf4241bc73fef7f11c59a283a69fe8051cdd31c6d8ff5a2b9ba219e7831fcf76` |
