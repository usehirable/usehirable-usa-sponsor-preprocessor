const assert = require('node:assert/strict');

const endpoint = 'https://app-usehirable-staging.vercel.app/api/visa-sponsorship-directory';

async function request(params) {
  const url = new URL(endpoint);
  url.search = new URLSearchParams({ country: 'us', limit: '1', ...params });
  const response = await fetch(url, { signal: AbortSignal.timeout(35000) });
  assert.equal(response.status, 200);
  return response.json();
}

async function main() {
  const first = await request({ page: '1' });
  const second = await request({ page: '2' });
  for (const [index, result] of [first, second].entries()) {
    assert.equal(result.activePage, index + 1);
    assert.equal(result.visibleStart, index + 1);
    assert.equal(result.visibleEnd, index + 1);
    assert.equal(result.companies.length, 1);
    assert.equal(result.companies[0].countryCode, 'US');
    assert.equal(result.sourceMode, 'remote');
  }
  assert.equal(first.totalCount, second.totalCount);
  const empty = await request({ search: 'zzzznovisasponsorcheckzzzz' });
  assert.equal(empty.filteredCount, 0);
  assert.equal(empty.visibleStart, 0);
  assert.equal(empty.visibleEnd, 0);
  assert.deepEqual(empty.companies, []);
  console.log(JSON.stringify({ totalCount: first.totalCount, latestChecked: first.latestChecked, pages: [1, 2], emptySearch: 'passed' }));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
