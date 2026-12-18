const { test } = require('node:test');
const assert = require('node:assert/strict');
const { existsSync } = require('node:fs');
const { mkdtemp, readFile, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { dirname, resolve, join } = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');
const { pythonCommands, invokePython, videoWatchdog } = require('../python-process.cjs');

test('only forward video progress extends the stall timeout', t=>{
  let expired=0;
  t.mock.timers.enable({apis:['setTimeout']});
  const watchdog=videoWatchdog(()=>expired++,100);
  for(let i=0;i<20;i++) {
    t.mock.timers.tick(80);
    watchdog.progress(i,false);
    assert.equal(expired,0);
  }
  t.mock.timers.tick(60);
  watchdog.progress(19,false);
  t.mock.timers.tick(40);
  assert.equal(expired,1);
  const retry=videoWatchdog(()=>expired++,100);
  retry.progress(0,false);
  retry.stop();
  t.mock.timers.tick(1000);
  assert.equal(expired,1);
});

test('Windows uses only a sibling pythonw for a configured interpreter', () => {
  const cli = 'D:\\字幕 工作台\\.venv\\Scripts\\python.exe';
  const gui = 'D:\\字幕 工作台\\.venv\\Scripts\\pythonw.exe';
  assert.deepEqual(pythonCommands(cli, 'win32', path => path === gui), [[gui], [cli]]);
  assert.deepEqual(pythonCommands(cli, 'win32', () => false), [[cli]]);
  assert.deepEqual(pythonCommands('custom.exe', 'win32'), [['custom.exe']]);
  assert.deepEqual(pythonCommands(undefined, 'win32')[0], ['pyw', '-3']);
  assert.deepEqual(pythonCommands(undefined, 'linux'), [['python3']]);
  assert.deepEqual(pythonCommands('/venv/bin/python', 'darwin'), [['/venv/bin/python']]);
});

test('a hidden command still reports stdout, stderr and a nonzero exit code', async () => {
  const options = { cwd:__dirname, env:{...process.env, CAPTION_PYTHON:process.execPath} };
  await assert.rejects(invokePython(['-e', 'console.log("字幕"); console.error("额度不足"); process.exitCode=2'], options),
    {code:2, stdout:'字幕\n', stderr:'额度不足\n'});
});

test('AI progress reports retry size without counting the failed batch twice', async()=>{
  const updates=[];
  const result=await invokePython(['-e','console.error("0/8\\n6/8\\n6/8 workers=2\\n6/8 batch=1\\n7/8\\n8/8"); console.log("{}")'],{
    cwd:__dirname,env:{...process.env,CAPTION_PYTHON:process.execPath},
    onProgress:(...args)=>updates.push(args)
  });
  assert.deepEqual(updates,[[0,8,0,0],[6,8,0,0],[6,8,0,2],[6,8,1,0],[7,8,0,0],[8,8,0,0]]);
  assert.equal(result.stdout.trim(),'{}');
});

test('FFmpeg progress stays monotonic and does not change the JSON result', async()=>{
  const updates=[];
  const script=[
    'console.error("out_time_us=N/A\\nprogress=continue")',
    'console.error("out_time_us=3150600\\nout_time_ms=3150600\\nprogress=continue")',
    'console.error("out_time_us=2000000\\nprogress=continue")',
    'console.error("out_time_ms=4012000\\nprogress=end")',
    'console.log(JSON.stringify({mode:"hard"}))',
  ].join(';');
  const result=await invokePython(['-e',script],{
    cwd:__dirname,env:{...process.env,CAPTION_PYTHON:process.execPath},
    onVideoProgress:(ms,end)=>updates.push([ms,end]),
  });
  assert.deepEqual(updates,[[0,false],[3150,false],[3150,false],[4012,true]]);
  assert.deepEqual(JSON.parse(result.stdout),{mode:'hard'});
});

test('failed exports keep diagnostics without exposing the status feed', async()=>{
  const script='console.error("frame=100\\nout_time_us=3000000\\nprogress=end\\n写入失败");process.exitCode=1';
  await assert.rejects(invokePython(['-e',script],{
    cwd:__dirname,env:{...process.env,CAPTION_PYTHON:process.execPath},onVideoProgress:()=>{},
  }),{code:1,stderr:'写入失败\n'});
});

const venv = process.env.CAPTION_PYTHON ? dirname(process.env.CAPTION_PYTHON) : resolve(__dirname, '../../.venv/Scripts');
test('Windows desktop commands and workers run without a console', {
  skip:process.platform !== 'win32' || !existsSync(join(venv, 'pythonw.exe'))
}, async t => {
  const cwd = await mkdtemp(join(tmpdir(), 'caption-window-'));
  t.after(() => rm(cwd, {recursive:true, force:true, maxRetries:3}));
  const env = {...process.env, CAPTION_PYTHON:join(venv, 'python.exe'), PYTHONUTF8:'1'};
  const probe = 'import ctypes; k=ctypes.windll.kernel32; flags=str((k.GetConsoleCP(),k.GetConsoleWindow())); ';
  const result = await invokePython(['-c', probe+'print(flags); print("中文")'], {cwd,env});
  assert.deepEqual(result.stdout.trim().split(/\r?\n/), ['(0, 0)', '中文']);
  await invokePython(['-c', probe+'from pathlib import Path; tmp=Path("flags.tmp"); tmp.write_text(flags); tmp.rename("flags")'], {cwd,env,worker:true});
  const output = join(cwd, 'flags');
  for (let i=0; i<100 && !existsSync(output); i++) await delay(50);
  assert.equal(await readFile(output, 'utf8'), '(0, 0)');
});
