// Configure this only in the isolated test project. A fresh scratch tab is
// created in its dedicated workbook, and the live importer is never called.
function rehearsePinnedUsaSponsorRelease() {
  const properties = PropertiesService.getScriptProperties();
  const workbookId = properties.getProperty('USA_REHEARSAL_WORKBOOK_ID');
  const liveWorkbookId = properties.getProperty('USA_LIVE_WORKBOOK_ID');
  if (!workbookId || !liveWorkbookId || workbookId === liveWorkbookId) {
    throw new Error('Configure distinct rehearsal and live workbook IDs');
  }

  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const book = SpreadsheetApp.openById(workbookId);
    const stateKey = 'USA_REHEARSAL_IMPORT_CURSOR';
    const saved = properties.getProperty(stateKey);
    const state = saved ? JSON.parse(saved) : null;
    if (state && (state.workbookId !== workbookId ||
        !/^USA_REHEARSAL_[a-f0-9-]{12}$/.test(state.sheet))) {
      throw new Error('USA rehearsal cursor does not match isolated target');
    }
    const name = state ? state.sheet : 'USA_REHEARSAL_' + Utilities.getUuid().slice(0, 12);
    const sheet = state ? book.getSheetByName(name) : book.insertSheet(name);
    if (!sheet) throw new Error('USA rehearsal cursor sheet is missing');
    const header = ['Publication commit', 'Chunk', 'Company', 'Country'];
    if (!state) sheet.getRange(1, 1, 1, header.length).setValues([header]);

    const saveCursor = cursor => properties.setProperty(stateKey, JSON.stringify({
      workbookId, sheet: name, cursor
    }));
    const receipt = readPinnedUsaSponsorRelease((companies, chunk) => {
      if (!state && chunk.index === 1) {
        saveCursor({ revision: chunk.revision, chunk: 0, verifiedRows: 0 });
      }

      const rows = companies.map(company => [
        chunk.revision, chunk.index, "'" + company.company_name, company.country_code
      ]);
      const lastRow = chunk.startRow + rows.length - 1;
      if (lastRow > sheet.getMaxRows()) {
        sheet.insertRowsAfter(sheet.getMaxRows(), lastRow - sheet.getMaxRows());
      }
      const range = sheet.getRange(chunk.startRow, 1, rows.length, header.length);
      range.setValues(rows);
      SpreadsheetApp.flush();
      const written = range.getValues();
      if (written.some((row, index) =>
          row[0] !== chunk.revision || row[1] !== chunk.index ||
          row[2] !== companies[index].company_name || row[3] !== 'US')) {
        throw new Error('USA rehearsal chunk readback mismatch');
      }
      saveCursor(chunk.cursor);
    }, properties.getProperty('USA_GITHUB_READ_TOKEN'), state && state.cursor);
    SpreadsheetApp.flush();
    if (sheet.getLastRow() - 1 !== receipt.staged) throw new Error('USA rehearsal sheet count mismatch');
    const result = Object.assign({ status: 'STAGED', sheet: name }, receipt);
    properties.deleteProperty(stateKey);
    console.log(JSON.stringify(result));
    return result;
  } finally {
    lock.releaseLock();
  }
}
