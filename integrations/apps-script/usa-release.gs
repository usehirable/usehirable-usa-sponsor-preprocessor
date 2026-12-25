// The existing importer supplies a staging writer. The writer must not replace
// the published snapshot until this function returns a complete receipt.
function readPinnedUsaSponsorRelease(stageChunk, githubToken) {
  const repository = 'usehirable/usehirable-usa-sponsor-preprocessor';
  const api = 'https://api.github.com/repos/' + repository;
  const headers = { Accept: 'application/vnd.github+json' };
  if (githubToken) headers.Authorization = 'Bearer ' + githubToken;

  function fetchJson(path, accept) {
    const response = UrlFetchApp.fetch(api + path, {
      headers: Object.assign({}, headers, { Accept: accept }),
      followRedirects: false,
      muteHttpExceptions: true
    });
    if (response.getResponseCode() !== 200) {
      throw new Error('USA sponsor source returned HTTP ' + response.getResponseCode());
    }
    return JSON.parse(response.getContentText('UTF-8'));
  }

  const [publication] = fetchJson(
    '/commits?sha=main&path=dist%2Fmanifest.json&per_page=1', headers.Accept
  );
  const revision = publication && publication.sha;
  if (typeof revision !== 'string' || !/^[a-f0-9]{40}$/.test(revision)) throw new Error('Invalid USA publication commit');
  const read = (filename) => fetchJson(
    '/contents/dist/' + filename + '?ref=' + revision,
    'application/vnd.github.raw+json'
  );
  const manifest = read('manifest.json');
  if (manifest.countryCode !== 'US' ||
      !Array.isArray(manifest.chunks) || !manifest.chunks.length ||
      manifest.chunks.length !== manifest.chunkCount ||
      !Number.isInteger(manifest.totalCompanies) || manifest.totalCompanies < 1 ||
      !Number.isInteger(manifest.chunkSize) || manifest.chunkSize < 1 ||
      !Number.isFinite(Date.parse(manifest.generatedAt))) {
    throw new Error('Invalid USA publication manifest');
  }

  let expectedTotal = 0;
  manifest.chunks.forEach((entry, offset) => {
    const index = offset + 1;
    if (entry.index !== index || entry.file !== 'usa-' + String(index).padStart(3, '0') + '.json' ||
        !Number.isInteger(entry.recordCount) || entry.recordCount < 1 ||
        entry.recordCount > manifest.chunkSize) throw new Error('Invalid USA manifest chunk');
    expectedTotal += entry.recordCount;
  });
  if (expectedTotal !== manifest.totalCompanies) throw new Error('USA manifest total mismatch');

  let staged = 0;
  for (const entry of manifest.chunks) {
    const chunk = read(entry.file);
    if (['version', 'countryCode', 'fiscalYear', 'quarter', 'chunkCount', 'chunkSize']
        .some((field) => chunk[field] !== manifest[field]) ||
        chunk.chunk !== entry.index || chunk.recordCount !== entry.recordCount ||
        !Array.isArray(chunk.companies) || chunk.companies.length !== entry.recordCount ||
        chunk.companies.some((company) => !company || typeof company.company_name !== 'string' ||
          !company.company_name.trim() || company.country_code !== 'US')) {
      throw new Error('Invalid USA publication chunk ' + entry.index);
    }
    stageChunk(chunk.companies, { revision, index: entry.index });
    staged += entry.recordCount;
  }
  return { revision, generatedAt: manifest.generatedAt, staged, chunks: manifest.chunkCount };
}
