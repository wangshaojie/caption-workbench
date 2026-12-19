const INVALID=/[<>:"/\\|?*\x00-\x1f]/g;
const EXPORT_EXTENSIONS=['srt','vtt','ass','json','mp4','mkv'];

function batchStem(value) {
  if (typeof value !== 'string') throw Error('文件名无效');
  const stem=Array.from(value.replace(INVALID,'_').replace(/[. ]+$/g,'').trim()).slice(0,120).join('');
  if (!stem) throw Error('文件名无效');
  return stem;
}

function batchFileName(stem, ext, {overwrite=false, reserved=[], exists=()=>false}={}) {
  const suffix=String(ext||'').toLowerCase();
  if (!EXPORT_EXTENSIONS.includes(suffix)) throw Error('不支持的导出格式');
  const base=batchStem(stem)+'-带字幕';
  const used=new Set(reserved);
  for (let n=1;n<=9999;n++) {
    const name=base+(n===1?'':'-'+n)+'.'+suffix;
    if (used.has(name)) continue;
    if (!overwrite && exists(name)) continue;
    return name;
  }
  throw Error('同名文件过多，请更换输出文件夹');
}

module.exports={batchStem,batchFileName,EXPORT_EXTENSIONS};
