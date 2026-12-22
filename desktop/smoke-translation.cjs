// Tests use generated captions and the bundled sample only. Optional network
// coverage queries MyMemory with "Hello world" and downloads the Argos EN→ZH pack.
const {_electron}=require(process.env.CAPTION_PLAYWRIGHT || 'playwright');
const fs=require('node:fs/promises');
const os=require('node:os');
const {resolve,join}=require('node:path');
const assert=require('node:assert/strict');
const network=process.env.CAPTION_TEST_TRANSLATION_NETWORK==='1';
const source=process.env.CAPTION_TEST_TRANSLATION_DIR;
const screenshotFolder=process.env.CAPTION_TEST_SHOTS;
const catalog=require('../caption_workbench/translation-models.json');

(async()=>{
 const temp=await fs.mkdtemp(join(os.tmpdir(),'caption-lang-'));
 const media=resolve(__dirname,'../examples/demo-en.mp4'),db=join(temp,'样例.db');
 const out=join(temp,'双语.mp4'),srt=join(temp,'示例.srt');
 await fs.writeFile(srt,'1\n00:00:00,000 --> 00:00:02,000\nHello world\n','utf8');
 const errors=[];
 const app=await _electron.launch({executablePath:require('electron'),args:[
    ...(process.env.CAPTION_HEADLESS==='1'?['--headless']:[]),'--user-data-dir='+join(temp,'profile'),__dirname],
    env:{...process.env,HF_HOME:join(temp,'cache'),HF_HUB_CACHE:join(temp,'cache','hub'),HF_HUB_OFFLINE:'1',
     CAPTION_LLM_API_KEY:'',CAPTION_LLM_BASE_URL:'',CAPTION_LLM_MODEL:''}});
 const p=await app.firstWindow();
 try{
   p.setDefaultTimeout(15000);
   p.on('pageerror',e=>errors.push(e.message));
   const button=name=>p.getByRole('button',{name,exact:true});
   const shot=async name=>{
     if(!screenshotFolder) return;
     await p.mouse.move(0,0);
     await p.waitForTimeout(250);
     await p.screenshot({path:join(screenshotFolder,'translator-'+name+'.png')});
   };
   await app.evaluate(({BrowserWindow,dialog},x)=>{
     BrowserWindow.getAllWindows()[0].setContentSize(1360,900);
     dialog.showOpenDialog=async(_,o)=>({canceled:false,filePaths:[o.title==='打开媒体'?x.media:x.srt]});
     dialog.showSaveDialog=async(_,o)=>({canceled:false,filePath:o.title==='保存新字幕工程'?x.db:x.out});
   },{media,srt,db,out});
   await button('设置').click();
   await button('翻译服务').click();
   await p.getByText(/MyMemory · 无需账号/).waitFor();
   assert.equal(await p.getByLabel('翻译目标语言').inputValue(),'auto');
   assert.equal(await p.getByLabel('服务地址').isVisible(),false);
   await shot('online');
   if(network || process.env.CAPTION_TEST_MYMEMORY==='1') {
     await p.getByLabel('翻译目标语言').selectOption('zh');
     await button('测试连接').click();
     const response=p.locator('.translation-test .result');
     await response.waitFor({timeout:35000});
     assert.match(await response.innerText(),/连接成功[\s\S]*耗时[\s\S]*Hello world → .*[\u4e00-\u9fff]/);
     console.log('MyMemory probe:',await response.innerText());
     await shot('connected');
     await p.getByLabel('翻译目标语言').selectOption('en');
     await response.waitFor({state:'detached'});
   }
   await button('离线翻译（中英）').click();
   await p.getByRole('button',{name:'下载 英语 → 中文 翻译包'}).waitFor();
   await shot('offline');
   await button('测试翻译').click();
   await p.locator('.translation-test [role=alert]').filter({hasText:'找不到离线翻译包'}).waitFor();
   const path=(await p.evaluate(()=>window.caption.modelLocations())).directories.translation;
   assert.equal(path,join(temp,'cache','models','translation'));
   await p.getByText(path,{exact:true}).waitFor();
   await button('手动安装说明').click();
   await p.getByText(/点击文件名从 Argos 下载/).waitFor();
   await button('手动安装说明').click();
   await button('自定义大模型').click();
   await p.getByLabel('服务地址').waitFor();
   await shot('llm');
   await button('取消').click();
   if(network){
     await button('导入字幕').click();
     await p.getByRole('button',{name:'导入 SRT / VTT'}).click();
     await p.getByText('工程已导入',{exact:true}).waitFor();
     await button('更多').click();
     assert.equal(await p.getByLabel('目标语言').inputValue(),'auto');
     await button('翻译全部 · 自动中英互译').click();
     await p.getByText('翻译完成',{exact:true}).waitFor({timeout:30000});
     await button('关闭').click();
     assert.match(await p.locator('.cue .text small').first().innerText(),/[\u4e00-\u9fff]/);
     console.log('MyMemory anonymous translation, automatic source detection and SRT import passed.');
     await p.reload();
   }
   await button('导入视频').click();
   await p.getByRole('switch',{name:'翻译字幕'}).check();
   const sourceLanguage=p.getByLabel('视频语言'), targetLanguage=p.getByLabel('目标语言');
   assert.equal(await targetLanguage.inputValue(),'auto');
   await sourceLanguage.selectOption('zh');
   assert.match(await targetLanguage.locator('option:checked').innerText(),/英语/);
   await sourceLanguage.selectOption('en');
   assert.match(await targetLanguage.locator('option:checked').innerText(),/中文/);
   await targetLanguage.selectOption('ja');
   await sourceLanguage.selectOption('');
   assert.equal(await targetLanguage.inputValue(),'ja');
   await p.getByLabel('目标语言').selectOption('zh');
   await p.getByLabel('翻译方式').selectOption('offline');
   await p.getByText('可离线识别',{exact:true}).waitFor();
   await button('生成并翻译字幕').click();
   await p.getByText(/请先下载「英语 → 中文」/).waitFor();
   await button('关闭消息').click();
   if(network) {
     await button('下载 英语 → 中文 翻译包').click();
     await p.locator('.package .ready,.package [role=alert]').first().waitFor({timeout:160000});
     assert.equal(await p.locator('.package .ready').count(),1);
     console.log('Real translation pack download passed.');
   } else {
     await fs.mkdir(path,{recursive:true});
     const file=catalog.en_zh.entry;
     await fs.copyFile(join(source,file),join(path,file));
     await button('刷新').click();
     await p.locator('.package .ready').waitFor();
   }
   await shot('installed');
   await button('测试翻译').click();
   const verified=p.locator('.translation-test [role=status]');
   await verified.waitFor({timeout:30000});
   assert.match(await verified.innerText(),/翻译成功[\s\S]*耗时[\s\S]*Hello world → .*[\u4e00-\u9fff]/);
   console.log('Offline probe:',await verified.innerText());
   await button('保存设置').click();
   await p.locator('dialog').waitFor({state:'hidden'});
   await button('生成并翻译字幕').click();
   await p.locator('.cue .text small').first().waitFor({timeout:65000});
   const translation=await p.locator('.cue .text small').first().innerText();
   assert.match(translation,/[\u4e00-\u9fff]/);
   console.log('Offline EN→ZH after real ASR:',translation);
   await button('下一步，导出视频').click();
   assert.equal(await p.getByLabel('字幕内容').inputValue(),'bilingual');
   // The native picker above returns this existing file just as after confirmation.
   await fs.writeFile(out,'previous export',{flag:'wx'});
   await button('导出带字幕视频 · MP4').click();
   await p.getByText('已导出 双语.mp4',{exact:true}).waitFor({timeout:35000});
   assert.ok((await fs.stat(out)).size>5000);
   // Keep a non-default format and track across a second full recognition + translation.
   await button('调整导出设置').click();
   await p.getByLabel(/添加可切换字幕轨/).check();
   await p.getByLabel('视频格式').selectOption('mkv');
   await p.getByLabel('字幕内容').selectOption('target');
   await app.evaluate(({dialog},path)=>{dialog.showSaveDialog=async()=>({canceled:false,filePath:path})},join(temp,'仅译文.mkv'));
   await button('导出带字幕视频 · MKV').click();
   await button('制作下一个视频').click({timeout:35000});
   await p.locator('main[data-step="import"]').waitFor();
   await button('导入视频').click();
   await button('生成并翻译字幕').click();
   await p.locator('.cue .text small').first().waitFor({timeout:65000});
   await button('下一步，导出视频').click();
   assert.equal(await p.getByLabel('字幕内容').inputValue(),'target');
   assert.equal(await p.getByLabel('视频格式').inputValue(),'mkv');
   assert.equal(await p.locator('.caption[data-track=source]').count(),0);
   assert.equal(await p.locator('.caption[data-track=target]').innerText(),translation);
   console.log('Next video: offline translation with translated-only MKV output retained.');
   await p.reload();
   await button('设置').click();
   await button('翻译服务').click();
   assert.equal(await button('离线翻译（中英）').getAttribute('aria-pressed'),'true');
   await button('取消').click();
   // Exercise cancellation while the local tokenizer/translator is loading.
   const next=join(temp,'继续翻译.db');
   await app.evaluate(({dialog},path)=>{dialog.showSaveDialog=async()=>({canceled:false,filePath:path})},next);
   await fs.writeFile(srt,Array.from({length:15},(_,i)=>{
     const stamp=n=>'00:00:'+String(n).padStart(2,'0')+',000';
     return (i+1)+'\n'+stamp(i)+' --> '+stamp(i+1)+'\nThis is test sentence number '+(i+1)+'.\n';
   }).join('\n'),'utf8');
   await button('导入字幕').click();
   await p.getByRole('button',{name:'导入 SRT / VTT'}).click();
   await p.getByText('工程已导入',{exact:true}).waitFor();
   await button('更多').click();
   await button('翻译全部 · 中文').click();
   await p.getByText(/正在翻译字幕 · 0 \/ 15 条/).waitFor();
   await button('停止翻译').click();
   await p.getByText(/已停止翻译/).waitFor();
   await button('翻译全部 · 中文').click();
   await p.getByText('翻译完成',{exact:true}).waitFor({timeout:45000});
   await button('关闭').click();
   assert.equal(await p.locator('.cue .text small').count(),15);
   console.log('Progress, cooperative cancellation, and resuming 15 offline subtitles passed.');
   assert.deepEqual(errors,[]);
   console.log('Missing package, offline ASR + translation, bilingual MP4 and settings persistence passed.');
 }catch(err) {
   console.error((await p.locator('body').innerText()).slice(-950),errors);
   throw err;
 } finally {
   await app.close();
   await fs.rm(temp,{recursive:true,force:true});
 }
})().catch(err=>{console.error(err);process.exitCode=1});
