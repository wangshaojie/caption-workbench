// Clean Windows profile. Offline with two local files, or opt in to network downloads.
const { _electron }=require(process.env.CAPTION_PLAYWRIGHT || 'playwright');
const fs=require('node:fs/promises');
const {join,resolve}=require('node:path');
const {tmpdir}=require('node:os');
const assert=require('node:assert/strict');

async function smoke() {
  const cpp=process.env.CAPTION_TEST_CPP_TINY;
  if(!(cpp && process.env.CAPTION_TEST_WHEEL) && process.env.CAPTION_TEST_COMPONENT_NETWORK!=='1')
    throw Error('Set CAPTION_TEST_WHEEL and CAPTION_TEST_CPP_TINY or opt in with CAPTION_TEST_COMPONENT_NETWORK=1.');
  const dir=await fs.mkdtemp(join(tmpdir(),'caption-first-'));
  const home=join(dir,'components');
  const sample=resolve(__dirname,'../examples/demo-en.mp4');
  const output=join(dir,'demo.mp4');
  const app=await _electron.launch({executablePath:require('electron'),args:['--user-data-dir='+join(dir,'profile'),__dirname],
    env:{...process.env,CAPTION_MANAGED_RUNTIME:'1',CAPTION_COMPONENT_HOME:home,
      HF_HOME:join(dir,'hf'),HF_HUB_CACHE:join(dir,'hub'),HF_HUB_OFFLINE:'1',
      CAPTION_LLM_API_KEY:'',CAPTION_LLM_BASE_URL:'',CAPTION_LLM_MODEL:''}});
  let page;
  try {
    page=await app.firstWindow();
    page.setDefaultTimeout(18000);
    const btn=name=>page.getByRole('button',{name,exact:true});
    const info=()=>page.evaluate(()=>window.caption.runtime());
    const waitForStep=async selector=>{
      await page.locator(selector+', [role=alert]').first().waitFor({timeout:240000});
      if(await page.locator('[role=alert]').count()) throw Error(await page.locator('[role=alert]').first().innerText());
    };
    await app.evaluate(({dialog},{sample,output})=>{
      dialog.showOpenDialog=async()=>({canceled:false,filePaths:[sample]});
      dialog.showSaveDialog=async()=>({canceled:false,filePath:output});
    },{sample,output});
    const fresh=await info();
    assert.ok(Object.values(fresh.groups).every(g=>g.source==='missing'));
    assert.equal((await page.evaluate(()=>window.caption.asrModels())).tiny.ready,false);
    await btn('导入视频').click();
    await page.getByText(/首次导入需要媒体工具/).waitFor();
    await page.getByText(fresh.home,{exact:true}).waitFor();
    await page.getByRole('button',{name:/组件目录与手动安装/}).click();
    await page.waitForFunction(()=>document.querySelector('textarea[aria-label="组件下载链接"]')?.value.includes('ffmpeg_binaries'));
    if(process.env.CAPTION_TEST_WHEEL) {
      const offline=join(home,'offline');
      await fs.mkdir(offline,{recursive:true});
      const name=require('../caption_workbench/components.json').media[0].file;
      await fs.writeFile(join(offline,name),'incomplete');
      await btn('校验并安装').click();
      await page.getByText(/SHA-256 校验失败/).first().waitFor();
      assert.equal((await info()).groups.media.source,'missing');
      await fs.copyFile(process.env.CAPTION_TEST_WHEEL,join(offline,name));
      await btn('校验并安装').click();
    } else await btn('安装FFmpeg 与 FFprobe').click();
    await page.waitForFunction(()=>document.querySelector('video')?.duration>0,{},{timeout:160000});
    assert.equal((await info()).groups.media.source,'installed');
    console.log('Fresh import, pinned FFmpeg, automatic return to the chosen video passed.');
    const prepare=page.getByRole('button',{name:/安装引擎和 Small/});
    await prepare.waitFor();
    assert.equal(await page.locator('aside .install-path').count(),0);
    if(cpp) {
      await btn('高级设置').click();
      await page.getByRole('combobox',{name:'识别引擎'}).selectOption('whisper.cpp');
      await page.getByRole('button',{name:/下载 Small 模型/}).waitFor();
      const folder=(await page.evaluate(()=>window.caption.modelLocations())).directories['whisper.cpp'];
      assert.equal(await page.locator('aside .install-path').count(),0);
      await fs.mkdir(folder,{recursive:true});
      await fs.copyFile(cpp,join(folder,'ggml-tiny.bin'));
      await btn('管理模型').click();
      await page.getByRole('button',{name:/将 Tiny .*设为默认/}).waitFor();
      await btn('取消').click();
      await waitForStep('.model-ready');
      console.log('Manual GGML Tiny and built-in whisper.cpp ready without faster-whisper.');
    } else {
      await prepare.click();
      await page.getByLabel('识别准备进度').waitFor();
      assert.equal(await page.locator('aside .install-path').count(),0);
      await waitForStep('.model-ready');
      assert.ok(Object.values((await info()).groups).every(g=>g.source==='installed'));
      console.log('Installed ASR, shared inference and Small.');
    }
    await page.getByLabel('视频语言').selectOption('en');
    await btn('生成字幕').click();
    await waitForStep('.cue');
    assert.match(await page.locator('.cue .text').first().innerText(),/hello/i);
    await btn('下一步，导出视频').click();
    await btn('导出带字幕视频 · MP4').click();
    await btn('制作下一个视频').waitFor({timeout:40000});
    assert.ok((await fs.stat(output)).size>1000);
    await page.reload();
    const groups=(await info()).groups;
    assert.equal(groups.media.source,'installed');
    for(const key of ['inference','asr']) assert.equal(groups[key].source,cpp?'missing':'installed');
    const models=await page.evaluate(engine=>window.caption.asrModels(engine),cpp?'whisper.cpp':'faster-whisper');
    assert.equal(models[cpp?'tiny':'small'].source,'download');
    console.log('Local recognition, hard subtitle MP4 and persistence passed.');
  } catch(error) {
    if(page) console.error((await page.locator('body').innerText()).slice(-1200));
    throw error;
  } finally {
    await app.close();
    await fs.rm(dir,{recursive:true,force:true,maxRetries:5});
  }
}
smoke().catch(error=>{console.error(error);process.exitCode=1});
