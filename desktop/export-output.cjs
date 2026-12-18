const fs = require('node:fs/promises');
const { basename, dirname, extname, join } = require('node:path');

const sameFile=(a,b)=>a.dev===b.dev && a.ino===b.ino;

// Called only for the path returned by the native save dialog. Never take an
// overwrite flag or a replacement path from the renderer.
async function exportPlan(file) {
  const target=join(await fs.realpath(dirname(file)),basename(file));
  let original;
  try {original=await fs.lstat(target,{bigint:true})}
  catch(error) {if(error.code!=='ENOENT') throw error}
  if(original && !original.isFile()) throw Error('不能覆盖文件夹或链接，请选择其他文件名');
  return {target,original};
}

async function checkUnchanged({target,original}) {
  const current=await fs.lstat(target,{bigint:true}).catch(error=>{
    if(error.code!=='ENOENT') throw error;
  });
  if(!current?.isFile() || !sameFile(current,original) || current.size!==original.size ||
     current.mtimeNs!==original.mtimeNs || current.ctimeNs!==original.ctimeNs)
    throw Error('目标文件已变动，未覆盖。请重新选择保存位置');
}

async function renderExport(plan,media,render) {
  const {target,original}=plan;
  // The Python commands already publish new files exclusively.
  if(!original) return render(target);
  if(media && sameFile(original,await fs.stat(media,{bigint:true})))
    throw Error('输出不得覆盖源视频，请使用其他文件名');
  await checkUnchanged(plan);
  const dir=await fs.mkdtemp(join(dirname(target),'.caption-export-'));
  const staged=join(dir,'output'+extname(target));
  try {
    const result=await render(staged);
    if(result.code!==0) return result;
    const output=await fs.lstat(staged);
    if(!output.isFile() || !output.size) throw Error('未生成有效文件，原文件已保留');
    await checkUnchanged(plan);
    // A single same-volume rename replaces the confirmed file only on success.
    // Never delete the existing file, including when another app has it open.
    try {await fs.rename(staged,target)}
    catch(error) {
      if(['EBUSY','EACCES','EPERM'].includes(error.code))
        throw Error('无法替换目标文件，原文件已保留。请关闭占用它的程序或另存为其他文件');
      throw error;
    }
    return {...result,data:media?{...result.data,output:target}:target};
  } finally {
    await fs.unlink(staged).catch(()=>{});
    await fs.rmdir(dir).catch(()=>{});
  }
}

module.exports={exportPlan,renderExport};
