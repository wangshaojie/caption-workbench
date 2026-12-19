const test=require('node:test');
const assert=require('node:assert/strict');
const {batchStem,batchFileName}=require('../batch-output.cjs');

test('batch output keeps the source stem and subtitle suffix',()=>{
  assert.equal(batchFileName('崇帧 第1集','srt'),'崇帧 第1集-带字幕.srt');
  assert.equal(batchFileName('trip.mp4'.replace(/\.mp4$/,''),'MP4'),'trip-带字幕.mp4');
});

test('existing files are kept unless overwrite is requested',()=>{
  const existing=new Set(['talk-带字幕.srt','talk-带字幕-2.srt']);
  assert.equal(batchFileName('talk','srt',{exists:n=>existing.has(n)}),'talk-带字幕-3.srt');
  assert.equal(batchFileName('talk','srt',{overwrite:true,exists:n=>existing.has(n)}),'talk-带字幕.srt');
});

test('files reserved earlier in the same batch always get a new name',()=>{
  assert.equal(batchFileName('talk','mp4',{overwrite:true,reserved:['talk-带字幕.mp4']}),'talk-带字幕-2.mp4');
});

test('unsafe filename characters are replaced and empty names rejected',()=>{
  assert.equal(batchStem(' a/b:c*d?.mp4 '),'a_b_c_d_.mp4');
  assert.throws(()=>batchStem('   '),/文件名无效/);
  assert.throws(()=>batchStem(42),/文件名无效/);
  assert.throws(()=>batchFileName('talk','exe'),/不支持的导出格式/);
});
