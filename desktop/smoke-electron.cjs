// Optional native Electron integration smoke. Requires the Playwright package
// and FFmpeg. It exercises real renderer/preload/main IPC/Python, replacing
// only the OS pickers with deterministic test paths.
const { _electron: electron } = require(process.env.CAPTION_PLAYWRIGHT || 'playwright');
const { copyFileSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmdirSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { resolve } = require('node:path');
const { spawnSync } = require('node:child_process');
const assert = require('node:assert/strict');
const {createServer} = require('node:http');

async function test() {
  const scratch=mkdtempSync(resolve(tmpdir(),'caption-native-'));
  const bundled=process.env.CAPTION_TEST_BUNDLED==='1';
  const nativeHeadless=process.env.CAPTION_HEADLESS==='1';
  const db=resolve(scratch,'工程.db');
  const out=resolve(scratch,'字幕.vtt');
  const movie=resolve(scratch,'素材.webm');
  const ff=spawnSync('ffmpeg',['-v','error','-f','lavfi','-i','color=c=blue:s=320x180:d=6','-f','lavfi','-i',
    'sine=frequency=440:duration=6','-c:v','libvpx-vp9','-c:a','libopus',movie],{encoding:'utf8'});
  if (ff.status!==0) throw Error(ff.stderr || 'FFmpeg failed');
  let application, failure='', quotaRequests=0;
  let correctionRequests=0, translatedSource='';
  const translations = createServer(async (req,res) => {
    if (req.url === '/v1/models' && req.method === 'GET') {
      if(req.headers.authorization !== 'Bearer test-only') return res.writeHead(401).end();
      res.writeHead(200,{'Content-Type':'application/json'});
      return res.end(JSON.stringify({data:[{id:'alpha'},{id:'test-model'},{id:'test-model'}]}));
    }
    if (req.url !== '/v1/chat/completions' || req.headers.authorization !== 'Bearer test-only') {
      res.writeHead(400).end();
      return;
    }
    let body='';
    for await (const chunk of req) body+=chunk;
    const {items,mode}=JSON.parse(JSON.parse(body).messages[1].content);
    if(mode==='correct') {
      correctionRequests++;
      const content=JSON.stringify({items:items.map(({id,source},i)=>({id,text:i?source:source+'!'}))});
      return res.end(JSON.stringify({choices:[{message:{content}}]}));
    }
    translatedSource=items[0].source;
    if(failure==='auth') return res.writeHead(401).end('do not echo this');
    if(failure==='offline') return req.socket.destroy();
    if(failure==='quota'){
      quotaRequests++;
      return res.writeHead(429,{'Content-Type':'application/json'}).end(
        JSON.stringify({error:{code:'insufficient_quota',message:'do not echo this'}}));
    }
    const content=JSON.stringify({items:items.map(({id})=>({id,text:'本地翻译测试'}))});
    res.end(JSON.stringify({choices:[{message:{content}}]}));
  });
  try {
    await new Promise(done=>translations.listen(0,'127.0.0.1',done));
    const start=()=>electron.launch({ executablePath:require('electron'), args:[...(nativeHeadless?['--headless','--ozone-platform=headless']:[]),
      '--user-data-dir='+resolve(scratch,'profile'), __dirname],env:{...process.env,
      ...(bundled?{HF_HOME:resolve(scratch,'empty'),HF_HUB_CACHE:resolve(scratch,'empty/hub')}:{}),
      CAPTION_LLM_API_KEY:'',CAPTION_LLM_BASE_URL:'',CAPTION_LLM_MODEL:'',
      XDG_CACHE_HOME:process.env.XDG_CACHE_HOME || scratch, XDG_CONFIG_HOME:process.env.XDG_CONFIG_HOME || scratch} });
    application=await start();
    let page=await application.firstWindow();
    const button=name=>page.getByRole('button',{name,exact:true});
    page.setDefaultTimeout(10000);
    page.on('pageerror',e=>console.error(e.message));
    await button('设置').click();
    const version=await application.evaluate(({app})=>app.getVersion());
    await page.getByRole('dialog').getByText('v'+version,{exact:true}).waitFor();
    await button('运行环境').click();
    await page.getByText('FFmpeg 与 FFprobe',{exact:true}).waitFor();
    const refresh=await button('刷新').evaluate(async el=>{
      const form=el.closest('form');
      const width=form.offsetWidth;
      el.click();
      // Inspect Vue's first render before the runtime IPC response can arrive.
      await Promise.resolve();
      return {label:el.innerText.trim(),spinning:!!el.querySelector('.spin'),disabled:el.matches(':disabled'),
        sameWidth:form.offsetWidth===width,sideMessage:form.parentElement.innerText.includes('正在处理')};
    });
    assert.deepEqual(refresh,{label:'刷新中',spinning:true,disabled:true,sameWidth:true,sideMessage:false});
    await button('刷新').waitFor();
    await button('翻译服务').click();
    assert.equal(await button('在线翻译（试用）').getAttribute('aria-pressed'),'true');
    await button('离线翻译（中英）').click();
    await page.getByText('中英离线翻译包',{exact:true}).waitFor();
    await button('自定义大模型').click();
    let model=page.getByRole('combobox',{name:'语言模型',exact:true});
    const provider=page.getByLabel('服务商',{exact:true});
    await provider.selectOption({label:'智谱 AI · GLM'});
    assert.equal(await page.getByLabel('服务地址').inputValue(),'https://open.bigmodel.cn/api/paas/v4');
    assert.match(await model.inputValue(),/^glm-/);
    await button('获取模型').click();
    await page.getByText(/远程服务需要 API 密钥/).waitFor();
    await model.click();
    const presetOptions=page.locator('#language-options [role=option]');
    assert.ok(await presetOptions.count()>=2);
    const other=await presetOptions.last().innerText();
    await presetOptions.last().click();
    assert.equal(await model.inputValue(),other);
    await page.getByLabel('API 密钥').fill('draft-only');
    await provider.selectOption({label:'MiniMax · 国内站'});
    assert.equal(await page.getByLabel('API 密钥').inputValue(),'');
    assert.match(await model.inputValue(),/^MiniMax-/);
    await provider.selectOption('');
    assert.equal(await model.inputValue(),'');
    await page.getByLabel('服务地址').fill('http://127.0.0.1:'+translations.address().port+'/v1');
    await model.fill('my-manual-name');
    await button('获取模型').click();
    await page.getByText(/请检查 API 密钥/).waitFor();
    assert.equal(await model.inputValue(),'my-manual-name');
    await page.getByLabel('API 密钥').fill('test-only');
    await button('获取模型').click();
    await page.getByText('已获取 2 个模型').waitFor();
    assert.equal(await model.inputValue(),'my-manual-name');
    await model.fill('test');
    assert.equal(await page.getByRole('option',{name:'alpha'}).count(),0);
    await page.getByRole('option',{name:'test-model'}).click();
    assert.equal(await model.inputValue(),'test-model');
    const probe=page.locator('.translation-test .result');
    failure='auth';
    await button('测试连接').click();
    await probe.filter({hasText:/身份验证失败.*401/}).waitFor();
    assert.doesNotMatch(await probe.innerText(),/test-only|do not echo this/);
    failure='';
    await button('测试连接').click();
    await probe.filter({hasText:/连接成功[\s\S]*耗时[\s\S]*你好世界 → 本地翻译测试/}).waitFor();
    assert.equal(translatedSource,'你好世界');
    assert.equal(await page.evaluate(async()=> (await window.caption.settings()).ready),false);
    await model.fill('changed');
    await probe.waitFor({state:'detached'});
    await model.fill('test-model');
    console.log('Draft connection test: authentication error, retry, fixed sample, timing and no implicit save passed.');
    await button('保存设置').click();
    await page.getByText('设置已保存',{exact:true}).waitFor();
    if(await page.evaluate(async()=> (await window.caption.settings()).persistent)){
      await button('设置').click(); await button('翻译服务').click();
      await model.fill('second-save');
      await button('保存设置').click();
      await page.getByText('设置已保存',{exact:true}).waitFor();
      await application.close();
      application=await start();
      page=await application.firstWindow();
      page.setDefaultTimeout(10000);
      await page.waitForFunction(async()=> (await window.caption.settings()).ready);
      await button('设置').click(); await button('翻译服务').click();
      model=page.getByRole('combobox',{name:'语言模型',exact:true});
      assert.equal(await model.inputValue(),'second-save');
      await model.fill('test-model');
      await button('保存设置').click();
      await page.getByText('设置已保存',{exact:true}).waitFor();
      console.log('Encrypted settings: replaced and reloaded after restarting Electron');
    }
    await button('设置').click(); await button('翻译服务').click();
    await button('获取模型').click();
    await page.getByText('已获取 2 个模型').waitFor();
    await model.press('Escape');
    await button('测试连接').click();
    await page.locator('.translation-test .result').filter({hasText:/连接成功/}).waitFor();
    await page.getByLabel('服务地址').fill('http://127.0.0.1:'+translations.address().port+'/v1/');
    await button('测试连接').click();
    await page.locator('.translation-test .result').filter({hasText:/HTTP 400/}).waitFor();
    await button('获取模型').click();
    await page.getByText(/请检查 API 密钥/).waitFor();
    await button('关闭').click();
    console.log('Language model picker: manual fallback, list, filter, selection and stored credential isolation passed');
    if(bundled) {
      const folder=mkdtempSync(resolve(scratch,'自定义模型-'));
      const locations=()=>page.evaluate(()=>window.caption.modelLocations());
      const original=await locations();
      assert.equal(original.root,resolve(scratch,'empty','models'));
      assert.ok(!require('node:fs').existsSync(original.root));
      await application.evaluate(({dialog},path)=>{
        dialog.showOpenDialog=async()=>({canceled:false,filePaths:[path]});
      },folder);
      await button('设置').click();
      await button('更改目录').click();
      await page.getByText(folder,{exact:true}).waitFor();
      await button('撤销更改').click();
      assert.equal((await locations()).root,original.root);
      await button('更改目录').click();
      await page.getByText('当前没有需要迁移的模型。').waitFor();
      await button('保存设置').click();
      await page.locator('dialog').waitFor({state:'hidden'});
      assert.equal((await locations()).root,folder);
      assert.equal((await page.evaluate(()=>window.caption.asrModels())).tiny.source,'builtin');
      await button('设置').click();
      await button('恢复默认目录').click();
      await page.getByText(original.root,{exact:true}).waitFor();
      await button('保存设置').click();
      await page.locator('dialog').waitFor({state:'hidden'});
      assert.deepEqual(await locations(),original);
      // Reset probes writability. Remove the empty test directory so the
      // offline recognition test below still starts with a pristine profile.
      assert.deepEqual(readdirSync(original.root),[]);
      rmdirSync(original.root);
      console.log('Model storage: undo, switch, built-in Tiny and reset passed');
    }
    const sourceLine=page.locator('.caption[data-track=source]');
    const targetLine=page.locator('.caption[data-track=target]');
    const color=line=>line.evaluate(el=>getComputedStyle(el).color);
    const step=n=>page.getByRole('navigation',{name:'制作步骤'}).getByRole('button').nth(n-1);
    const checkStep=async n=>{
      await page.locator('main[data-step="'+['import','recognize','style','export'][n-1]+'"]').waitFor();
      assert.equal(await step(n).getAttribute('aria-current'),'step');
      assert.equal(await page.locator('.inspector nav').count(),0);
      assert.equal(await page.locator('.inspector').count(),Number(n!==1));
      assert.equal(await page.getByRole('switch',{name:'翻译字幕'}).count(),Number(n===2));
      assert.equal(await page.locator('.cue-panel').count(),Number(n===3));
      assert.equal(await button('译文样式').count(),Number(n===3));
      assert.equal(await page.getByLabel(/压制字幕到视频/).count(),Number(n===4));
    };
    await checkStep(1);
    for(const n of [2,3,4]) assert.ok(await step(n).isDisabled());
    // Detect both absent tracks and silent streams before starting a job. Track 2
    // starts with silence, so sampling just the beginning would reject it.
    const noAudio=resolve(scratch,'无音轨.webm'), multi=resolve(scratch,'双音轨.webm');
    const clips=spawnSync('ffmpeg',['-v','error','-i',movie,'-f','lavfi','-i','anullsrc=d=6',
      '-map','0:v','-c:v','copy',noAudio,
      '-filter_complex','[0:a]adelay=4000:all=1[late]','-map','0:v','-map','1:a','-map','[late]',
      '-c:v','copy','-c:a','libopus','-t','6',multi],{encoding:'utf8',windowsHide:true});
    assert.equal(clips.status,0,clips.stderr);
    await application.evaluate(({dialog},files)=>{
      dialog.showOpenDialog=async()=>({canceled:false,filePaths:[files.shift()]});
    },[noAudio,multi]);
    await button('导入视频').click();
    const warning=page.locator('.tip[role=alert]');
    await warning.filter({hasText:'视频没有音轨'}).waitFor();
    assert.ok(await button('生成字幕').isDisabled());
    await button('导入字幕').click();
    await page.getByRole('button',{name:'导入 SRT / VTT'}).waitFor();
    await button('关闭').click();
    await page.locator('.filename').click();
    await warning.filter({hasText:'音轨 1 全程静音'}).waitFor();
    assert.ok(await button('生成字幕').isDisabled());
    await button('高级设置').click();
    await page.getByLabel('识别音轨').selectOption('1');
    await page.locator('.tip').filter({hasText:'生成后自动保存'}).waitFor();
    if(bundled) assert.ok(await button('生成字幕').isEnabled());
    await page.getByLabel('识别音轨').selectOption('0');
    await warning.filter({hasText:'音轨 1 全程静音'}).waitFor();
    assert.ok(await button('生成字幕').isDisabled());
    console.log('Import audio checks: missing, silent, and delayed audio on a second track passed');
    await page.reload();
    await application.evaluate(({ dialog }, x) => {
      dialog.showOpenDialog=async(_owner,opts)=>({canceled:false,filePaths:[opts.title==='打开媒体'?x.movie:opts.title==='打开字幕工程'?x.db:x.sample]});
      dialog.showSaveDialog=async(_owner,opts)=>({canceled:false,filePath:opts.title==='保存新字幕工程'?x.db:x.out});
    },{db,out,movie,sample:resolve(__dirname,'../examples/sample.srt')});
    await button('导入字幕').click();
    await page.getByRole('button',{name:'导入 SRT / VTT'}).click();
    await page.getByText('工程已导入',{exact:true}).waitFor();
    await checkStep(3);
    assert.ok(await step(2).isDisabled());
    await button('译文样式').click();
    assert.equal(await targetLine.textContent(),'译文样式示例');
    await button('黑底白字').click();
    assert.equal(await color(targetLine),'rgb(255, 255, 255)');
    await page.reload();
    await button('打开工程').click();
    await checkStep(3);
    await button('译文样式').click();
    assert.equal(await button('黑底白字').getAttribute('aria-pressed'),'true');
    await button('重置译文样式').click();
    assert.equal(await color(targetLine),'rgb(255, 223, 0)');
    await button('原文样式').click();
    assert.equal(await button('经典白字').getAttribute('aria-pressed'),'true');
    await button('导入视频').click();
    await page.waitForFunction(()=>document.querySelector('video')?.readyState>=1);
    await button('下一条字幕').click();
    await page.waitForFunction(()=>document.querySelector('video').currentTime===3);
    assert.match(await page.locator('.cue.selected').innerText(),/河岸的灯/);
    await button('上一条字幕').click();
    await page.waitForFunction(()=>document.querySelector('video').currentTime===0.5);
    assert.match(await page.locator('.cue.selected').innerText(),/汾河/);
    await page.getByRole('button',{name:/河岸的灯一盏盏亮了/}).click();
    const time=await page.locator('video').evaluate(v=>v.currentTime);
    assert.equal(time,3);
    await page.locator('.cue.selected .edit').click();
    await page.getByRole('textbox',{name:'字幕文本'}).fill('嗯，燈慢慢亮了');
    await page.getByRole('button',{name:'保存',exact:true}).click();
    await page.getByText('已保存字幕改动',{exact:true}).waitFor();
    await button('更多').click();
    await button('原文转简体').click();
    await page.getByText('已将 1 条原文转为简体',{exact:true}).waitFor();
    await button('关闭').click();
    await button('文本优化').click();
    await button('预览修改').click();
    await page.locator('.suggestion').waitFor();
    assert.equal(await page.locator('.suggestion .before').innerText(),'嗯，灯慢慢亮了');
    assert.equal(await page.locator('.suggestion .after').innerText(),'灯慢慢亮了。');
    await button('应用 1 条').click();
    await page.getByText(/已优化 1 条字幕/).waitFor();
    assert.equal(correctionRequests,0);
    assert.equal(await page.locator('.cue .text').filter({hasText:'灯慢慢亮了。'}).count(),1);
    await button('质检').click();
    await page.getByRole('button',{name:'运行质检'}).click();
    await page.getByText('未发现质检问题',{exact:true}).waitFor();
    await button('关闭').click();
    await button('下一步，导出视频').click();
    await checkStep(4);
    await page.getByLabel(/仅导出字幕文件/).check();
    await page.getByLabel('字幕格式').selectOption('vtt');
    await button('导出字幕文件 · VTT').click();
    await page.getByText('已导出 字幕.vtt',{exact:true}).waitFor();
    assert.equal(await button('打开视频').count(),0);
    assert.ok(await button('打开所在文件夹').isVisible());
    assert.ok(await button('制作下一个视频').isVisible());
    assert.match(readFileSync(out,'utf8'),/WEBVTT[\s\S]+灯慢慢亮了。/);
    await button('返回校对与样式').click();
    await checkStep(3);
    await step(1).click();
    await checkStep(1);
    page.once('dialog',d=>d.dismiss());
    await button('更换视频').click();
    await button('返回校对与样式').click();
    await checkStep(3);
    assert.equal(await page.locator('.cue .text').filter({hasText:'灯慢慢亮了。'}).count(),1);
    await button('更多').click();
    failure='auth';
    await button('翻译全部 · 英语').click();
    await page.getByRole('alert').filter({hasText:/身份验证失败.*API 密钥.*401/}).waitFor();
    assert.doesNotMatch(await page.getByRole('alert').innerText(),/do not echo this|test-only/);
    failure='';
    await button('翻译全部 · 英语').click();
    await page.getByText('翻译完成',{exact:true}).waitFor();
    await button('关闭').click();
    await page.locator('.cue .text small').first().getByText('本地翻译测试').waitFor();
    console.log('Native Electron smoke: imported, sought, edited, checked, exported VTT and translated via loopback');
    if(bundled || process.env.CAPTION_TEST_WHISPER_MODEL){
      const projects=resolve(scratch,'profile','projects');
      const databases=()=>readdirSync(projects).filter(name=>name.endsWith('.db'));
      const rendered=resolve(scratch,'压制.mp4');
      await application.evaluate(({dialog},x)=>{
        dialog.showOpenDialog=async(_owner,opts)=>({canceled:false,filePaths:[opts.title.includes("模型目录")?x.model:opts.title.includes('缓存')?x.scratch:x.movie]});
        dialog.showSaveDialog=async()=>{throw Error('Generation must not open a save dialog')};
      },{model:process.env.CAPTION_TEST_WHISPER_MODEL,movie:resolve(__dirname,"../examples/demo-en.mp4"),scratch});
      await page.reload();
      await button('导入视频').click();
      await checkStep(2);
      await page.getByText('中文识别结果自动转为简体').waitFor();
      assert.equal(await page.locator('aside .install-path').count(),0);
      const catalog=await page.evaluate(()=>window.caption.asrModels());
      if(bundled) {
        assert.equal(catalog.tiny.source,'builtin');
        assert.deepEqual(Object.keys(catalog).filter(id=>catalog[id].ready),['tiny']);
        await page.getByText('可离线识别',{exact:true}).waitFor();
        assert.equal(await page.getByLabel('识别模型').inputValue(),'tiny');
        assert.equal(await page.locator('#model option').count(),1);
        assert.equal(await button('下载并生成字幕').count(),0);
      }
      await button('管理模型').click();
      await page.getByRole('navigation',{name:'设置分类'}).waitFor();
      assert.equal(await page.getByRole('navigation',{name:'设置分类'}).getByRole('button').count(),9);
      await button('运行环境').click();
      await page.getByText('FFmpeg 与 FFprobe',{exact:true}).waitFor();
      await page.getByText('faster-whisper 引擎',{exact:true}).waitFor();
      await button('存储与缓存').click();
      await button('选择缓存目录').click();
      await page.getByLabel('自动清理已完成任务的缓存').selectOption('7');
      await button('保存设置').click();
      await button('管理模型').click();
      await button('存储与缓存').click();
      await page.getByText(resolve(realpathSync(scratch),'caption-workbench-cache'),{exact:true}).waitFor();
      assert.equal(await page.getByLabel('自动清理已完成任务的缓存').inputValue(),'7');
      await button('识别模型').click();
      const missing=Object.keys(catalog).filter(name=>catalog[name].source==='missing');
      if(missing.length) await page.getByRole('button',{name:/^下载 /}).first().waitFor();
      assert.equal(await page.getByRole('button',{name:/^下载 /}).count(),missing.length);
      await button('手动安装说明').click();
      const locations=await page.evaluate(()=>window.caption.modelLocations());
      await page.getByText(locations.directories['faster-whisper'],{exact:true}).waitFor();
      await page.getByLabel('手动安装示例').selectOption('large-v3');
      await page.getByText(/preprocessor_config.json/).waitFor();
      await button('whisper.cpp').click();
      await page.getByText(locations.directories['whisper.cpp'],{exact:true}).waitFor();
      await page.getByText('ggml-large-v3.bin',{exact:true}).waitFor();
      if(bundled) assert.equal(await page.getByRole('button',{name:/^下载 /}).count(),5);
      await button('语音识别').click();
      assert.equal(await page.getByLabel('默认识别引擎').inputValue(),'faster-whisper');
      await button('关闭').click();
      for(const n of [3,4]) assert.ok(await step(n).isDisabled());
      await step(1).click();
      await checkStep(1);
      await step(2).click();
      await checkStep(2);
      if(!bundled) {
        await button('高级设置').click();
        await button('本地模型目录').click();
      }
      await page.getByLabel('视频语言').selectOption('en');
      await button('本地整理 · 主题与术语').click();
      await button('AI 校正').click();
      await button('保存设置').click();
      assert.ok(await page.getByRole('switch',{name:'文本优化'}).isChecked());
      await page.getByRole('switch',{name:'翻译字幕'}).check();
      await page.getByLabel('目标语言').selectOption('zh');
      failure='quota';
      await button('生成并翻译字幕').click();
      await page.locator('progress').waitFor();
      await checkStep(2);
      assert.ok(await step(3).isDisabled());
      const alert=page.getByRole('alert');
      await alert.filter({hasText:/余额或额度不足.*429/}).waitFor({timeout:45000});
      await checkStep(3);
      assert.equal(await page.getByRole('dialog').count(),0);
      assert.equal(correctionRequests,1);
      assert.equal(quotaRequests,1);
      assert.ok(translatedSource.endsWith('!'));
      assert.doesNotMatch(await alert.innerText(),/do not echo this|test-only/);
      assert.equal(databases().length,1);
      const asrDb=resolve(projects,databases()[0]);
      assert.match(await sourceLine.innerText(),/Hello world/i);
      if(process.env.CAPTION_ERROR_SCREENSHOT) await page.screenshot({path:process.env.CAPTION_ERROR_SCREENSHOT});
      await button('翻译设置').click();
      await page.getByLabel('服务地址').waitFor();
      await button('关闭').click();
      failure='offline';
      await button('重试翻译').click();
      await alert.filter({hasText:/无法连接语言服务/}).waitFor();
      await page.reload();
      await button('最近工程').click();
      await page.locator('.recent-list button').first().click();
      await page.getByText('上次处理未完成').waitFor();
      await button('导入视频').click();
      await page.locator('video').waitFor();
      assert.equal(correctionRequests,1);
      assert.equal(quotaRequests,1);
      failure='';
      await button('继续处理').click();
      await page.locator('.cue .text small').first().getByText('本地翻译测试').waitFor();
      assert.equal(await alert.count(),0);
      assert.equal(correctionRequests,1,'retrying translation must not repeat optimization');
      assert.equal(databases().length,1);
      await checkStep(3);
      if(!bundled) {
        // Reloading clears local file tokens. Select the custom model again before testing reuse.
        await step(2).click();
        await button('高级设置').click();
        await button('本地模型目录').click();
        await button('移除本地模型').waitFor();
        await step(3).click();
        await checkStep(3);
      }
      const show=spawnSync(process.env.CAPTION_PYTHON || 'python3',['-m','caption_workbench','show',asrDb],
        {cwd:resolve(__dirname,'..'),encoding:'utf8'});
      assert.equal(show.status,0,show.stderr);
      assert.match(show.stdout,/Hello world/i);
      await button('译文样式').click();
      assert.equal(await targetLine.textContent(),'本地翻译测试');
      assert.match(await sourceLine.textContent(),/Hello world/i);
      const strip=page.getByRole('switch',{name:'去除标点',exact:true});
      assert.ok(!await strip.isChecked());
      await strip.check();
      const editTrack=async (name,text)=>{
        await page.locator('.cue .edit').first().click();
        await button(name).click();
        await page.getByRole('textbox',{name:'字幕文本'}).fill(text);
        await button('保存').click();
        await page.locator('dialog').waitFor({state:'hidden'});
      };
      await editTrack('译文 · zh','本地，翻译测试！');
      await editTrack('配音稿 · zh','配音内容。');
      assert.equal(await targetLine.innerText(),'本地 翻译测试');
      assert.doesNotMatch(await sourceLine.innerText(),/\p{P}/u);
      assert.doesNotMatch(await page.locator('.cue .text').first().innerText(),/\p{P}/u);
      await strip.uncheck();
      assert.equal(await targetLine.innerText(),'本地，翻译测试！');
      assert.match(await sourceLine.innerText(),/!/);
      await strip.check();
      await page.locator('.cue .edit').first().click();
      await button('配音稿 · zh').click();
      assert.equal(await page.getByRole('textbox',{name:'字幕文本'}).inputValue(),'配音内容。');
      await button('关闭').click();
      const original=await sourceLine.boundingBox(), translation=await targetLine.boundingBox();
      assert.ok(translation.y+translation.height<=original.y+0.5,'translation should fit above the original');
      await page.getByRole('slider',{name:/字号/}).press('ArrowRight');
      await button('顶部').click();
      await button('原文样式').click();
      assert.equal(await button('底部').getAttribute('aria-pressed'),'true');
      assert.equal(await color(sourceLine),'rgb(255, 255, 255)');
      assert.equal(await color(targetLine),'rgb(255, 223, 0)');
      await button('下一步，导出视频').click();
      await checkStep(4);
      await step(3).click();
      await checkStep(3);
      await step(4).click();
      await checkStep(4);
      assert.equal(await page.getByLabel('字幕内容').inputValue(),'bilingual');
      assert.ok(await strip.isChecked());
      await page.getByLabel('字幕内容').selectOption('source');
      assert.equal(await targetLine.count(),0);
      await page.getByLabel('字幕内容').selectOption('target');
      assert.equal(await sourceLine.count(),0);
      assert.equal(await color(targetLine),'rgb(255, 223, 0)');
      const translated=resolve(scratch,'译文.ass');
      await application.evaluate(({dialog},x)=>{
        dialog.showSaveDialog=async(_,opts)=>({canceled:false,filePath:opts.title==='导出 ASS'?x.translated:x.rendered});
      },{translated,rendered});
      await page.getByLabel(/仅导出字幕文件/).check();
      await page.getByLabel('字幕格式').selectOption('ass');
      await button('导出字幕文件 · ASS').click();
      await page.getByText('已导出 译文.ass',{exact:true}).waitFor();
      const content=readFileSync(translated,'utf8');
      assert.match(content,/Style: Default,Microsoft YaHei,47,&H0000DFFF,/);
      assert.match(content,/本地 翻译测试/);
      assert.doesNotMatch(content,/本地，|翻译测试！/);
      assert.doesNotMatch(content,/Hello world/i);
      await button('调整导出设置').click();
      await page.getByLabel(/压制字幕到视频/).check();
      await page.getByLabel('字幕内容').selectOption('bilingual');
      const exportVideo=async(name,stage)=>{
        // A short stream copy can finish between two Playwright polls.
        await page.evaluate(()=>{
          const states=[];
          const observer=new MutationObserver(()=>{
            const bar=document.querySelector('.export-progress progress');
            if(bar) states.push({value:bar.value,text:bar.parentElement.innerText});
          });
          observer.observe(document.querySelector('.inspector'),{subtree:true,attributes:true,childList:true,characterData:true});
          window.getExportStates=()=>{observer.disconnect();return states};
        });
        await button('导出带字幕视频 · MP4').click();
        await page.getByText('已导出 '+name,{exact:true}).waitFor({timeout:30000});
        const states=await page.evaluate(()=>window.getExportStates());
        assert.ok(states.some(s=>s.value===0 && s.text.includes(stage)));
        assert.ok(states.some(s=>s.value>0 && s.text.includes('已处理')));
        assert.ok(states.every((s,i)=>s.value<100 && (!i || s.value>=states[i-1].value)));
        assert.equal(await page.locator('.complete').innerText(),'100%');
        assert.equal(await page.locator('.export-progress').count(),0);
      };
      await button('导出带字幕视频 · MP4').click();
      await button('取消导出').click();
      await page.getByText('已取消视频导出，工程已保留').waitFor();
      assert.ok(!readdirSync(scratch).includes('压制.mp4'));
      await exportVideo('压制.mp4','正在压制字幕');
      console.log('Custom cache, recovery after reload, cancellation and re-export passed.');
      const frame=spawnSync('ffmpeg',['-v','error','-ss','1','-i',rendered,'-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-']);
      assert.equal(frame.status,0);
      let yellow=0, white=0;
      for (let i=0;i<frame.stdout.length;i+=3) {
        if(i<frame.stdout.length/2) {
          if(frame.stdout[i]>145 && frame.stdout[i+1]>120 && frame.stdout[i+2]<90) yellow++;
        } else if(frame.stdout[i]>155 && frame.stdout[i+1]>155 && frame.stdout[i+2]>155) white++;
      }
      assert.ok(yellow>50,'Expected yellow captions in the upper half of the rendered movie');
      assert.ok(white>50,'Expected white captions in the lower half of the rendered movie');
      const soft=resolve(scratch,'软字幕.mp4');
      await application.evaluate(({dialog},filePath)=>{
        dialog.showSaveDialog=async()=>({canceled:false,filePath});
      },soft);
      await button('调整导出设置').click();
      await page.getByLabel(/添加可切换字幕轨/).check();
      await exportVideo('软字幕.mp4','正在写入字幕轨');
      const probe=spawnSync('ffprobe',['-v','error','-select_streams','s','-show_entries','stream=codec_name','-of','csv=p=0',soft],{encoding:'utf8'});
      assert.equal(probe.status,0);
      assert.match(probe.stdout,/mov_text/);
      const extracted=spawnSync('ffmpeg',['-v','error','-i',soft,'-map','0:s:0','-f','srt','pipe:1'],{encoding:'utf8',windowsHide:true});
      assert.equal(extracted.status,0);
      assert.match(extracted.stdout,/本地 翻译测试/);
      assert.match(extracted.stdout,/Hello world/i);
      const lines=extracted.stdout.split(/\r?\n/).filter(s=>!s.includes('-->') && !/^\d+$/.test(s));
      assert.doesNotMatch(lines.join(''),/\p{P}/u);
      console.log('Native Electron smoke: real MP4 recognition, automatic translation and styled bilingual video export');
      const second=resolve(scratch,'第二段.mp4');
      copyFileSync(resolve(__dirname,'../examples/demo-en.mp4'),second);
      await application.evaluate(({dialog,shell},files)=>{
        dialog.showSaveDialog=async()=>{throw Error('Generation must not open a save dialog')};
        globalThis.mediaPickerCalls=0;
        dialog.showOpenDialog=async()=>{
          globalThis.mediaPickerCalls++;
          const path=files.shift();
          return path?{canceled:false,filePaths:[path]}:{canceled:true,filePaths:[]};
        };
        // Exercise both IPC handlers without starting an external player or file manager.
        globalThis.opened=[];
        shell.openPath=async path=>{globalThis.opened.push(['play',path]);return ''};
        shell.showItemInFolder=path=>globalThis.opened.push(['reveal',path]);
      },[null,resolve(scratch,'缺失.mp4'),second]);
      await assert.rejects(page.evaluate(()=>window.caption.openVideo('unknown')),/文件尚未导出/);
      await button('打开视频').click();
      await button('打开所在文件夹').click();
      await page.locator('.next-video button:enabled').waitFor();
      assert.deepEqual(await application.evaluate(()=>globalThis.opened),[['play',soft],['reveal',soft]]);
      if(process.env.CAPTION_COMPLETE_SCREENSHOT) await page.screenshot({path:process.env.CAPTION_COMPLETE_SCREENSHOT});
      await button('制作下一个视频').click();
      await checkStep(1);
      assert.equal(await application.evaluate(()=>globalThis.mediaPickerCalls),0);
      for(const n of [2,3,4]) assert.ok(await step(n).isDisabled());
      await button('最近工程').waitFor();
      assert.equal(await page.locator('.recent-list button').count(),1);
      await button('最近工程').click();
      assert.ok(await button('导入视频').isVisible());
      await button('导入视频').click();
      await page.locator('.import-page .primary:enabled').waitFor();
      await checkStep(1);
      assert.equal(await alert.count(),0);
      await button('导入视频').click();
      await alert.waitFor();
      await checkStep(1);
      assert.equal(databases().length,1);
      await button('导入视频').click();
      await checkStep(2);
      assert.equal(await page.locator('.filename').innerText(),'第二段.mp4');
      assert.equal(await page.locator('.caption').count(),0);
      assert.equal(await alert.count(),0);
      assert.equal(databases().length,1);
      assert.equal(await page.getByLabel('视频语言').inputValue(),'en');
      assert.equal(await page.getByLabel('目标语言').inputValue(),'zh');
      assert.equal(await page.getByLabel('翻译方式').inputValue(),'llm');
      assert.ok(await page.getByRole('switch',{name:'文本优化'}).isChecked());
      assert.ok(await page.getByRole('switch',{name:'翻译字幕'}).isChecked());
      if(bundled) assert.equal(await page.getByLabel('识别模型').inputValue(),'tiny');
      else assert.ok(await button('移除本地模型').isVisible());
      for(const n of [3,4]) assert.ok(await step(n).isDisabled());
      await page.getByRole('switch',{name:'翻译字幕'}).uncheck();
      await page.getByRole('switch',{name:'文本优化'}).uncheck();
      await button('生成字幕').click();
      await sourceLine.waitFor({timeout:45000});
      await checkStep(3);
      assert.match(await sourceLine.textContent(),/Hello world/i);
      assert.equal(await targetLine.count(),0);
      assert.equal(correctionRequests,1,'disabled optimization must skip AI correction');
      await button('下一步，导出视频').click();
      await checkStep(4);
      assert.equal(await page.getByLabel('字幕内容').inputValue(),'source');
      assert.ok(await page.getByLabel(/添加可切换字幕轨/).isChecked());
      assert.ok(await strip.isChecked());
      await page.getByLabel(/仅导出字幕文件/).check();
      assert.equal(await page.getByLabel('字幕格式').inputValue(),'ass');
      assert.equal(databases().length,2);
      await application.evaluate(({dialog},x)=>{
        dialog.showOpenDialog=async(_,opts)=>{
          if(opts.defaultPath!==x.folder) throw Error('Expected the autosave directory');
          return {canceled:false,filePaths:[x.asrDb]};
        };
      },{folder:realpathSync(projects),asrDb});
      await page.reload();
      await button('最近工程').waitFor();
      assert.equal(await page.locator('.recent-list button').count(),0);
      await button('最近工程').click();
      assert.equal(await page.locator('.recent-list button').count(),2);
      await button('最近工程').click();
      assert.equal(await page.locator('.recent-list button').count(),0);
      await button('最近工程').click();
      await assert.rejects(page.evaluate(()=>window.caption.choose('recentProject','../out-2026-12-01_10-10-10-deadbeef.db')),/无效的工程名/);
      await page.locator('.recent-list button').first().click();
      await checkStep(3);
      assert.ok(await strip.isChecked());
      await strip.uncheck();
      assert.match(await sourceLine.textContent(),/Hello world/i);
      await page.reload();
      await button('打开工程').click();
      await checkStep(3);
      await page.locator('.cue .text small').first().getByText('本地，翻译测试！').waitFor();
      await button('历史').click();
      await page.getByText(/文本优化 · 1 条/).waitFor();
      await page.locator('dialog .item').filter({hasText:/^#1 /}).getByRole('button',{name:'恢复'}).click();
      await page.getByText('已恢复，历史版本仍保留').waitFor();
      assert.doesNotMatch(await sourceLine.textContent(),/!$/);
      assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('caption-preferences')).autoOptimize),false);
      if(bundled) assert.equal(require('node:fs').existsSync(resolve(scratch,'empty/models')),false);
      console.log('Native Electron smoke: opening the video, cancel and failure recovery, next video, retained settings and separate project history passed');
    }
  } finally {
    translations.close();
    await application?.close();
    rmSync(scratch,{recursive:true,force:true});
  }
}
test().catch(e=>{ console.error(e); process.exitCode=1; });
