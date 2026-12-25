// Exercise the actual generated offline reader script, without network or browser dependencies.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const script = /<script>([\s\S]*?)<\/script><\/body>/.exec(page)[1];
const ids = [...page.matchAll(/<article id="([^"]+)"/g)].map(match => match[1]);
const lessonIds = [...page.matchAll(/class="lesson-link" data-target="([^"]+)"/g)].map(match => match[1]);

function reader(hash) {
  const articles = ids.map(id => ({id, hidden: id !== 'home', textContent: id}));
  const nav = id => ({
    dataset: {target: id}, href: '#' + id, textContent: id, active: false,
    getAttribute: () => '#' + id,
    classList: {toggle(_, active) { this.owner.active = active; }},
  });
  const links = lessonIds.map(nav);
  const home = nav('home');
  const navigation = [home, ...links];
  for (const link of navigation) link.classList.owner = link;
  const elements = Object.fromEntries(['search', 'count', 'prev', 'next'].map(id => [
    id, {id, hidden: true, addEventListener() {}},
  ]));
  const listeners = {};
  const location = {hash};
  const document = {
    title: 'initial',
    body: {classList: {remove() {}}},
    getElementById: id => articles.find(a => a.id === id) || elements[id],
    querySelectorAll(selector) {
      switch (selector) {
        case 'article': return articles;
        case '.lesson-link': return links;
        case 'nav a': return navigation;
        case 'pre': return [];
        default: throw Error('Unexpected selector: ' + selector);
      }
    },
    querySelector(selector) {
      if (selector === 'article:not([hidden]) h1') {
        const active = articles.find(a => !a.hidden);
        return active && {textContent: active.id};
      }
      if (selector === '.mobile-toggle') return {addEventListener() {}};
      return elements[selector.slice(1)];
    },
  };
  const window = {scrollTo() {}, addEventListener(type, callback) {listeners[type] = callback;}};
  vm.runInNewContext(script, {document, window, location});
  return {
    location, elements, document, navigation,
    visible: () => articles.filter(a => !a.hidden).map(a => a.id),
    change(hash) {location.hash = hash; listeners.hashchange();},
  };
}

function check(r, id, originalHash) {
  assert.deepEqual(r.visible(), [id]);
  assert.equal(r.document.title, id + ' · 教程全集');
  assert.equal(r.location.hash, originalHash); // Never replace a user's URL.
  assert.deepEqual(r.navigation.filter(a => a.active).map(a => a.dataset.target),
    id === 'home' || lessonIds.includes(id) ? [id] : []);
}

test('missing or nonexistent article hashes select home', () => {
  for (const hash of ['', '#home', '#not-a-real-article']) check(reader(hash), 'home', hash);
});

test('ordinary and percent-encoded lesson hashes select one article', () => {
  const id = lessonIds[3];
  check(reader('#' + id), id, '#' + id);
  const escaped = '#%64' + id.slice(1);
  check(reader(escaped), id, escaped);
  const r = reader('#' + id);
  assert.equal(r.elements.prev.href, '#' + lessonIds[2]);
  assert.equal(r.elements.next.href, '#' + lessonIds[4]);
  assert.equal(r.elements.prev.hidden, false);
  assert.equal(r.elements.next.hidden, false);
  r.change('#' + ids.at(-1)); // supporting article (not part of lesson nav).
  check(r, ids.at(-1), '#' + ids.at(-1));
  assert.equal(r.elements.prev.hidden, true);
  assert.equal(r.elements.next.hidden, true);
});

test('nonarticle element IDs cannot hide every reader article', () => {
  for (const id of ['search', 'count', 'prev', 'next']) check(reader('#' + id), 'home', '#' + id);
});

test('malformed URL encoding falls back safely, on initial navigation and hashchange', () => {
  for (const hash of ['#%', '#%ZZ', '#%E0%A4']) check(reader(hash), 'home', hash);
  const hash = '#' + lessonIds[5];
  const r = reader(hash);
  r.change('#%E0%A4');
  check(r, 'home', '#%E0%A4');
  assert.equal(r.elements.prev.hidden, true);
  assert.equal(r.elements.next.hidden, true);
  r.change('#search');
  check(r, 'home', '#search');
  r.change(hash);
  check(r, lessonIds[5], hash);
});
