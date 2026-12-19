/* XfsNet documentation – theme, navigation, code blocks, scroll-spy and search. No dependencies. */
(function () {
  'use strict';
  var doc = document.documentElement;

  // ---------------------------------------------------------------- theme
  var themeBtn = document.getElementById('theme-btn');
  if (themeBtn) themeBtn.addEventListener('click', function () {
    var next = doc.dataset.theme === 'dark' ? 'light' : 'dark';
    doc.dataset.theme = next;
    try { localStorage.setItem('xfsnet-theme', next); } catch (e) { /* private mode */ }
  });

  // ---------------------------------------------------------------- mobile sidebar
  var menuBtn = document.getElementById('menu-btn');
  var backdrop = document.getElementById('sidebar-backdrop');
  function closeNav() { document.body.classList.remove('nav-open'); }
  if (menuBtn) menuBtn.addEventListener('click', function () { document.body.classList.toggle('nav-open'); });
  if (backdrop) backdrop.addEventListener('click', closeNav);
  var active = document.querySelector('.sidebar a.active');
  if (active && active.scrollIntoView) active.scrollIntoView({ block: 'center' });

  // ---------------------------------------------------------------- code blocks: language label + copy
  var LANG = { csharp: 'C#', json: 'JSON', bash: 'Shell', powershell: 'PowerShell', xml: 'XML', http: 'HTTP', text: 'Text', html: 'HTML', yaml: 'YAML', console: 'Console', javascript: 'JavaScript' };
  document.querySelectorAll('.highlight').forEach(function (block) {
    var code = block.querySelector('code');
    if (!code) return;
    var m = /language-([\w-]+)/.exec(code.className);
    var lang = m ? m[1] : 'text';
    var head = document.createElement('div');
    head.className = 'code-head';
    var label = document.createElement('span');
    label.textContent = LANG[lang] || lang;
    var btn = document.createElement('button');
    btn.className = 'copy-btn';
    btn.type = 'button';
    btn.textContent = 'Copy';
    btn.addEventListener('click', function () {
      var text = code.innerText.replace(/\n$/, '');
      var done = function () {
        btn.textContent = 'Copied';
        btn.classList.add('done');
        setTimeout(function () { btn.textContent = 'Copy'; btn.classList.remove('done'); }, 1600);
      };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done);
      else {
        var ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); done(); } catch (e) { /* ignore */ }
        document.body.removeChild(ta);
      }
    });
    head.appendChild(label);
    head.appendChild(btn);
    block.insertBefore(head, block.firstChild);
  });

  // ---------------------------------------------------------------- code tabs: <div class="code-tabs" data-tabs="A|B">
  document.querySelectorAll('.code-tabs').forEach(function (group) {
    var names = (group.getAttribute('data-tabs') || '').split('|');
    var blocks = Array.prototype.filter.call(group.children, function (c) { return c.classList.contains('highlight'); });
    if (!blocks.length) return;
    var bar = document.createElement('div');
    bar.className = 'tab-bar';
    blocks.forEach(function (b, i) {
      var t = document.createElement('button');
      t.type = 'button';
      t.textContent = names[i] || ('Tab ' + (i + 1));
      t.addEventListener('click', function () {
        blocks.forEach(function (x, j) { x.hidden = j !== i; });
        bar.querySelectorAll('button').forEach(function (x, j) { x.classList.toggle('active', j === i); });
      });
      bar.appendChild(t);
      if (i > 0) b.hidden = true; else t.classList.add('active');
    });
    group.insertBefore(bar, group.firstChild);
  });

  // ---------------------------------------------------------------- TOC scroll-spy
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll('#toc-list a'));
  if (tocLinks.length) {
    var targets = tocLinks.map(function (a) { return document.getElementById(decodeURIComponent(a.hash.slice(1))); }).filter(Boolean);
    // A section chosen by click (or by the URL hash) stays highlighted until the reader scrolls by hand.
    // Without this, short sections at the end of a page could never become active: they cannot reach the top.
    var chosen = location.hash ? decodeURIComponent(location.hash.slice(1)) : null;
    var markToc = function (id) {
      tocLinks.forEach(function (a) { a.classList.toggle('active', decodeURIComponent(a.hash.slice(1)) === id); });
    };
    var setActive = function () {
      if (chosen && document.getElementById(chosen)) { markToc(chosen); return; }
      var atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      var current = targets[0];
      if (atBottom) current = targets[targets.length - 1];
      else for (var i = 0; i < targets.length; i++) {
        if (targets[i].getBoundingClientRect().top < 140) current = targets[i];
      }
      if (current) markToc(current.id);
    };
    var release = function () { chosen = null; };
    tocLinks.forEach(function (a) {
      a.addEventListener('click', function () { chosen = decodeURIComponent(a.hash.slice(1)); markToc(chosen); });
    });
    ['wheel', 'touchmove', 'keydown', 'mousedown'].forEach(function (ev) {
      window.addEventListener(ev, function (e) {
        if (ev === 'mousedown' && e.target.closest && e.target.closest('#toc-list')) return;
        release();
      }, { passive: true });
    });
    window.addEventListener('hashchange', function () { chosen = decodeURIComponent(location.hash.slice(1)); setActive(); });
    window.addEventListener('scroll', setActive, { passive: true });
    setActive();
  }

  // ---------------------------------------------------------------- search
  var modal = document.getElementById('search-modal');
  var input = document.getElementById('search-input');
  var list = document.getElementById('search-results');
  var openBtn = document.getElementById('search-btn');
  var INDEX = window.XFSNET_SEARCH || [];
  var base = (function () {
    var s = document.querySelector('script[src$="search-index.js"]');
    return s ? s.getAttribute('src').replace(/assets\/search-index\.js$/, '') : '';
  })();
  var sel = 0;

  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function mark(text, terms) {
    var out = esc(text);
    terms.forEach(function (t) {
      if (t.length < 2) return;
      out = out.replace(new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig'), '<mark>$1</mark>');
    });
    return out;
  }
  function snippet(text, terms) {
    var lower = text.toLowerCase();
    var pos = -1;
    for (var i = 0; i < terms.length && pos < 0; i++) pos = lower.indexOf(terms[i]);
    if (pos < 0) return text.slice(0, 140) + '…';
    var start = Math.max(0, pos - 60);
    return (start > 0 ? '…' : '') + text.slice(start, start + 170) + '…';
  }

  function count(text, term) {
    var n = 0, i = text.indexOf(term);
    while (i >= 0 && n < 20) { n++; i = text.indexOf(term, i + term.length); }
    return n;
  }

  // Every result points at the section where the words occur and shows the text around them.
  function search(q) {
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) return [];
    var results = [];
    INDEX.forEach(function (p) {
      var pageTitle = p.t.toLowerCase();
      var parts = [{ t: null, id: null, x: p.x }].concat(p.h);
      var all = (pageTitle + ' ' + parts.map(function (s) { return (s.t || '') + ' ' + s.x; }).join(' ')).toLowerCase();
      if (!terms.every(function (t) { return all.indexOf(t) >= 0; })) return;

      var titleBonus = 0;
      terms.forEach(function (t) { if (pageTitle.indexOf(t) >= 0) titleBonus += 12; });
      var found = 0;

      parts.forEach(function (sec) {
        var head = (sec.t || '').toLowerCase();
        var text = sec.x.toLowerCase();
        if (!terms.every(function (t) { return head.indexOf(t) >= 0 || text.indexOf(t) >= 0 || pageTitle.indexOf(t) >= 0; })) return;
        var score = titleBonus;
        var hits = 0;
        terms.forEach(function (t) {
          if (head.indexOf(t) >= 0) score += 10;
          var c = count(text, t);
          hits += c;
          score += Math.min(c, 8);
        });
        if (!hits && (!sec.t || !sec.x)) return;   // no words in the text and nothing to quote: skip
        found++;
        results.push({
          score: score, url: p.u + (sec.id ? '#' + sec.id : ''), title: p.t, sec: p.s,
          heading: sec.t, snip: hits ? snippet(sec.x, terms) : (sec.x ? sec.x.slice(0, 140) + '…' : '')
        });
      });

      // The words occur on the page, but spread over several sections
      if (!found) results.push({ score: titleBonus + 3, url: p.u, title: p.t, sec: p.s, heading: null, snip: snippet(parts.map(function (s) { return s.x; }).join(' '), terms) });
    });
    results.sort(function (a, b) { return b.score - a.score; });
    return results.slice(0, 12);
  }

  function render() {
    var q = input.value.trim();
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    var res = search(q);
    sel = 0;
    if (!q) { list.innerHTML = '<li class="empty">Type to search commands, events, options…</li>'; return; }
    if (!res.length) { list.innerHTML = '<li class="empty">No results for “' + esc(q) + '”</li>'; return; }
    list.innerHTML = res.map(function (r, i) {
      return '<li' + (i === 0 ? ' class="sel"' : '') + '><a href="' + base + r.url + '">' +
        '<div class="r-sec">' + esc(r.sec) + '</div>' +
        '<div class="r-title">' + esc(r.title) + (r.heading ? ' <small>› ' + mark(r.heading, terms) + '</small>' : '') + '</div>' +
        (r.snip ? '<div class="r-snip">' + mark(r.snip, terms) + '</div>' : '') + '</a></li>';
    }).join('');
  }

  function open() {
    if (!modal) return;
    modal.hidden = false;
    input.value = '';
    render();
    input.focus();
  }
  function close() { if (modal) modal.hidden = true; }

  if (openBtn) openBtn.addEventListener('click', open);
  if (modal) modal.addEventListener('click', function (e) { if (e.target.hasAttribute('data-close')) close(); });
  if (input) {
    input.addEventListener('input', render);
    input.addEventListener('keydown', function (e) {
      var items = list.querySelectorAll('li a');
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (!items.length) return;
        sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
        list.querySelectorAll('li').forEach(function (li, i) { li.classList.toggle('sel', i === sel); });
        items[sel].scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter' && items[sel]) {
        window.location.href = items[sel].href;
        close();
      }
    });
  }
  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); open(); }
    else if (e.key === '/' && !/input|textarea/i.test(document.activeElement.tagName)) { e.preventDefault(); open(); }
    else if (e.key === 'Escape') { close(); closeNav(); }
  });
})();
