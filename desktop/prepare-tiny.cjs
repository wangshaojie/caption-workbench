// Local-only staging for development and electron-builder. Never fetch weights.
const { createHash } = require('node:crypto');
const { createReadStream } = require('node:fs');
const { copyFile, mkdir, stat } = require('node:fs/promises');
const { join, resolve } = require('node:path');
const { tiny } = require('./asr-catalog.json');
const { modelStore } = require('./asr-models.cjs');

const destination = join(__dirname,'resources','models','faster-whisper-tiny');
async function verify(folder) {
  for (const [file,[size,digest]] of Object.entries(tiny.files)) {
    const path = join(folder,file);
    if ((await stat(path)).size !== size) throw Error('Tiny 文件大小不符，检查 '+path);
    const hash = digest.length===64 ? createHash('sha256') : createHash('sha1').update('blob '+size+'\0');
    for await (const bytes of createReadStream(path)) hash.update(bytes);
    if (hash.digest('hex') !== digest) throw Error('Tiny 文件校验失败，检查 '+path);
  }
}

async function prepare(source) {
  const home = process.env.HF_HOME || resolve(__dirname,'../.cache/huggingface');
  const store = modelStore(join(home,'models'),process.env.HF_HUB_CACHE || join(home,'hub'),null,destination);
  const folder = source ? resolve(source) : await store.find('tiny');
  if (!folder) throw Error('缺少内置 Tiny 模型。请运行 npm run prepare:tiny -- <本地 Tiny 目录> 后再打包。');
  await verify(folder);
  if (folder !== destination) {
    await mkdir(destination,{recursive:true});
    for (const file of Object.keys(tiny.files)) await copyFile(join(folder,file),join(destination,file));
    await verify(destination);
  }
  console.log('Tiny 模型校验通过，已准备好离线资源。');
}
module.exports = () => prepare();
module.exports.verify = () => verify(destination);
if (require.main === module) prepare(process.argv[2]).catch(error=>{
  console.error(error.message);
  process.exitCode=1;
});
