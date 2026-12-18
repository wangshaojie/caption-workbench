const fs = require('node:fs/promises');
const { basename, dirname, join } = require('node:path');
const { randomUUID } = require('node:crypto');

async function saveSettingsFile(filename, data) {
  // Windows may virtualize AppData on another drive. Resolve the existing
  // directory, since the final file may not exist on the first save.
  const dir = await fs.realpath(dirname(filename));
  const target = join(dir, basename(filename));
  const temp = target + '.' + randomUUID() + '.tmp';
  try {
    await fs.writeFile(temp, data, { flag:'wx', mode:0o600, flush:true });
    await fs.rename(temp, target);
  } catch (error) {
    if (error.code !== 'EEXIST') await fs.unlink(temp).catch(()=>{});
    throw error;
  }
}

module.exports = { saveSettingsFile };
