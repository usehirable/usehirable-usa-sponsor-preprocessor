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

test('resumes the pinned revision without fetching the moving pointer or rewriting verified rows', () => {
  let cursor;
  const first = importer();
  assert.throws(() => first.read((rows, chunk) => {
    if (chunk.index === 3) throw new Error('interrupted write');
    cursor = chunk.cursor;
  }), /interrupted write/);
  assert.equal(cursor.chunk, 2);

  const retry = importer();
  let nextRow = cursor.verifiedRows + 2;
  const receipt = retry.read((rows, chunk) => {
    assert.equal(chunk.startRow, nextRow);
    nextRow += rows.length;
  }, undefined, cursor);
  assert.equal(receipt.staged, nextRow - 2);
  assert.ok(retry.fetched.every(url => !url.includes('/commits?')));
  assert.ok(retry.fetched[1].includes('usa-003.json'));
  assert.throws(() => retry.read(() => {}, undefined, {
    ...cursor, verifiedRows: cursor.verifiedRows + 1
  }), /cursor row count mismatch/);
});

test('isolated rehearsal resumes after seven verified chunks when Sunday publishes again', () => {
  const rehearsal = fs.readFileSync(path.join(__dirname, 'usa-isolated-rehearsal.gs'), 'utf8');
  const newRevision = 'b'.repeat(40);
  const entries = Array.from({ length: 9 }, (_, index) => ({
    index: index + 1,
    file: 'usa-' + String(index + 1).padStart(3, '0') + '.json',
    recordCount: 1
  }));
  const manifest = {
    version: 1, countryCode: 'US', fiscalYear: 2026, quarter: 1,
    chunkCount: entries.length, chunkSize: 1, totalCompanies: entries.length,
    generatedAt: '2026-12-20T00:00:00Z', chunks: entries
  };
  const properties = new Map([
    ['USA_REHEARSAL_WORKBOOK_ID', 'isolated'],
    ['USA_LIVE_WORKBOOK_ID', 'live']
  ]);
  const rows = [];
  const writes = [];
  const requested = [];
  let currentRevision = revision;
  let interrupted = true;
  let locked = false;
  let sheetName;
  const sheet = {
    getMaxRows: () => 100,
    getLastRow: () => rows.length,
    getRange(start, count) {
      return {
        setValues(values) {
          assert.ok(locked);
          writes.push(start);
          for (const [offset, row] of values.entries()) {
            rows[start - 1 + offset] = row.map(value =>
              typeof value === 'string' && value.startsWith("'") ? value.slice(1) : value
            );
          }
        },
        getValues: () => rows.slice(start - 1, start - 1 + count)
      };
    }
  };
  const context = vm.createContext({
    console: { log() {} },
    Utilities: { getUuid: () => '12345678-abcd' },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: key => properties.get(key),
        setProperty: (key, value) => properties.set(key, value),
        deleteProperty: key => properties.delete(key)
      })
    },
    LockService: {
      getScriptLock: () => ({
        waitLock() { assert.equal(locked, false); locked = true; },
        releaseLock() { locked = false; }
      })
    },
    SpreadsheetApp: {
      flush() { assert.ok(locked); },
      openById(id) {
        assert.equal(id, 'isolated');
        return {
          insertSheet(name) { assert.equal(sheetName, undefined); sheetName = name; return sheet; },
          getSheetByName(name) { assert.equal(name, sheetName); return sheet; }
        };
      }
    },
    UrlFetchApp: {
      fetch(url) {
        const target = new URL(url);
        const name = path.basename(target.pathname);
        requested.push(name);
        if (interrupted && name === 'usa-008.json') {
          return { getResponseCode: () => 503 };
        }
        if (name !== 'commits') assert.equal(target.searchParams.get('ref'), revision);
        let payload = manifest;
        if (name === 'commits') payload = [{ sha: currentRevision }];
        if (name.startsWith('usa-')) {
          const entry = entries.find(item => item.file === name);
          payload = {
            ...manifest, chunk: entry.index, recordCount: 1,
            companies: [{ company_name: '=Employer ' + entry.index, country_code: 'US' }]
          };
        }
        return { getResponseCode: () => 200, getContentText: () => JSON.stringify(payload) };
      }
    }
  });
  vm.runInContext(code + '\n' + rehearsal, context);

  assert.throws(() => context.rehearsePinnedUsaSponsorRelease(), /HTTP 503/);
  assert.equal(locked, false);
  const state = JSON.parse(properties.get('USA_REHEARSAL_IMPORT_CURSOR'));
  assert.deepEqual(state.cursor, { revision, chunk: 7, verifiedRows: 7 });

  currentRevision = newRevision;
  interrupted = false;
  requested.length = 0;
  writes.length = 0;
  const receipt = context.rehearsePinnedUsaSponsorRelease();

  assert.deepEqual(requested, ['manifest.json', 'usa-008.json', 'usa-009.json']);
  assert.deepEqual(writes, [9, 10]);
  assert.equal(receipt.revision, revision);
  assert.equal(receipt.staged, 9);
  assert.equal(rows.length, 10);
  assert.equal(new Set(rows.slice(1).map(row => row[2])).size, 9);
  assert.equal(properties.has('USA_REHEARSAL_IMPORT_CURSOR'), false);
  assert.equal(locked, false);
});
