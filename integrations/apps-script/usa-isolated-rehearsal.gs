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
    const name = 'USA_REHEARSAL_' + Utilities.getUuid().slice(0, 12);
    const sheet = book.insertSheet(name);
    const header = ['Publication commit', 'Chunk', 'Company', 'Country'];
    sheet.getRange(1, 1, 1, header.length).setValues([header]);
    let nextRow = 2;
    const receipt = readPinnedUsaSponsorRelease((companies, chunk) => {
      const rows = companies.map(company => [
        chunk.revision, chunk.index,
        // Force source labels to remain literal text in Sheets.
        "'" + company.company_name, company.country_code
      ]);
      const lastRow = nextRow + rows.length - 1;
      if (lastRow > sheet.getMaxRows()) {
        sheet.insertRowsAfter(sheet.getMaxRows(), lastRow - sheet.getMaxRows());
      }
      sheet.getRange(nextRow, 1, rows.length, header.length).setValues(rows);
      nextRow = lastRow + 1;
    }, properties.getProperty('USA_GITHUB_READ_TOKEN'));
    SpreadsheetApp.flush();
    if (sheet.getLastRow() - 1 !== receipt.staged) throw new Error('USA rehearsal sheet count mismatch');
    const result = Object.assign({ status: 'STAGED', sheet: name }, receipt);
    console.log(JSON.stringify(result));
    return result;
  } finally {
    lock.releaseLock();
  }
}
