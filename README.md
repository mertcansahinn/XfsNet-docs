# xfsnet.dev – XfsNet documentation site

Static documentation site for XfsNet, served by GitHub Pages at <https://xfsnet.dev>.

No framework and no Node.js: the HTML pages in the root are generated from Markdown.

```
_src/pages/*.md      page sources (front matter: title, description, lead)
_src/build.py        generator – navigation (NAV) is defined at the top
assets/css/site.css  theme (light/dark)
assets/js/site.js    theme toggle, mobile menu, copy buttons, code tabs, TOC, search
assets/search-index.js   generated search index
*.html               generated pages – commit them
CNAME                custom domain for GitHub Pages
.nojekyll            serve files as-is (no Jekyll processing)
```

## Editing

```bash
pip install markdown pygments
# edit _src/pages/<page>.md
python _src/build.py
```

Then commit the changed `.md` **and** the regenerated `.html` / `assets/search-index.js` files.

### Markdown extras

- Links between pages: `[Cancellation](cancellation.md#anchor)` – converted to `.html`.
- Callouts: `!!! note "Title"`, `!!! tip`, `!!! warning`, `!!! danger`, `!!! info` (indent the body 4 spaces).
- Code tabs:

  ~~~html
  <div class="code-tabs" data-tabs="First|Second" markdown="1">

  ```csharp
  // first
  ```

  ```csharp
  // second
  ```

  </div>
  ~~~

- New page: add the `.md` file and an entry in `NAV` in `_src/build.py`.

## Local preview

```bash
python -m http.server 8000
# http://localhost:8000
```
