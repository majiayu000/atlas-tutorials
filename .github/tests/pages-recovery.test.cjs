// Run from any directory: node --test .github/tests/pages-recovery.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const read = file => fs.readFileSync(path.join(__dirname, '../..', file), 'utf8');
const fallback = read('404.html'), reader = read('index.html');
const site = new URL('https://example.test/atlas-tutorials/');
const links = [...fallback.matchAll(/<a\b([^>]*)>/gi)].map(match => ({
  href: /\bhref="([^"]*)"/i.exec(match[1])?.[1],
  id: /\bid="([^"]*)"/i.exec(match[1])?.[1],
})).filter(a => a.href);

test('a missing URL identifies the error instead of serving an old lesson', () => {
  assert.match(fallback, /<h1>[^<]*(?:找不到|未找到)[^<]*<\/h1>/);
  assert.doesNotMatch(fallback, /<article\b[^>]*\bid="doc-tutorials--/);
});

test('directory and reader recovery still work at every depth without JavaScript', () => {
  for (const missing of ['missing', 'guides/missing.html', 'old/deep/missing/']) {
    const url = new URL(missing, site);
    const targets = links.map(link => new URL(link.href, url).href);
    assert.ok(targets.includes(new URL('guides/', site).href), missing);
    assert.ok(targets.includes(site.href), missing);
  }
});

test('the recovery link keeps each real lesson bookmark and never changes origin', () => {
  const link = links.find(a => a.id === 'reader');
  assert.ok(link);
  const js = [...fallback.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].map(m => m[1]).join('\n');
  const lessons = [...reader.matchAll(/<article id="(doc-tutorials--[^"]+)"/g)].map(m => m[1]);
  assert.ok(lessons.length > 0);
  for (const fragment of ['', '#home', ...lessons.map(id => '#' + id), '#%ZZ', '#//other.example/']) {
    const location = new URL('missing/deep/' + fragment, site);
    const anchor = new URL(link.href, location);
    vm.runInNewContext(js, {location, document: {getElementById: id => id === 'reader' ? anchor : null}});
    assert.equal(anchor.href, site.href + fragment);
    assert.equal(location.href, new URL('missing/deep/' + fragment, site).href);
  }
});
