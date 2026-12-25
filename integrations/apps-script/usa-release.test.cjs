const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const revision = 'a'.repeat(40);
const dir = path.resolve(__dirname, '../..');
const code = fs.readFileSync(path.join(__dirname, 'usa-release.gs'), 'utf8');

function importer(failLast = false) {
  const fetched = [];
  const context = vm.createContext({
    UrlFetchApp: {
      fetch(url, options) {
        fetched.push(url);
        assert.equal(options.followRedirects, false);
        if (url.includes('/commits?')) {
          return { getResponseCode: () => 200, getContentText: () => JSON.stringify([{ sha: revision }]) };
        }
        const target = new URL(url);
        assert.equal(target.searchParams.get('ref'), revision);
        const name = path.basename(target.pathname);
        if (failLast && name === 'usa-006.json') return { getResponseCode: () => 404 };
        return {
          getResponseCode: () => 200,
          getContentText: () => fs.readFileSync(path.join(dir, 'dist', name), 'utf8')
        };
      }
    }
  });
  vm.runInContext(code, context);
  return { read: context.readPinnedUsaSponsorRelease, fetched };
}

test('stages the full published US release from one commit', () => {
  const { read, fetched } = importer();
  const staged = [];
  const expected = JSON.parse(fs.readFileSync(path.join(dir, 'dist/manifest.json'), 'utf8'));
  const receipt = read((companies, chunk) => staged.push([companies.length, chunk.revision]));
  assert.equal(receipt.staged, expected.totalCompanies);
  assert.equal(staged.length, expected.chunkCount);
  assert.ok(staged.every(([, ref]) => ref === revision));
  assert.equal(fetched.length, expected.chunkCount + 2);
});

test('a missing chunk cannot produce a publication receipt', () => {
  const { read } = importer(true);
  assert.throws(() => read(() => {}), /HTTP 404/);
});
