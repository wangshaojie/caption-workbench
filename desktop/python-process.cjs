const { execFile, spawn } = require('node:child_process');
const { existsSync } = require('node:fs');
const { win32 } = require('node:path');
const { promisify } = require('node:util');
const { createInterface } = require('node:readline');

const exec = promisify(execFile);

function pythonCommands(configured, platform = process.platform, exists = existsSync) {
  if (platform !== 'win32') return [[configured || 'python3']];
  if (!configured) return [['pyw', '-3'], ['py', '-3'], ['python']];

  // A venv launcher can start a second console interpreter despite windowsHide.
  // Only substitute the GUI interpreter from the very same environment.
  if (win32.isAbsolute(configured) && /^python\.exe$/i.test(win32.basename(configured))) {
    const gui = win32.join(win32.dirname(configured), 'pythonw.exe');
    if (exists(gui)) return [[gui], [configured]];
  }
  return [[configured]];
}

function startWorker(exe, args, options) {
  return new Promise((resolve, reject) => {
    // On Windows detaching can allocate a separate console. Ignored stdio
    // and unref let the worker continue without holding Electron open.
    const child = spawn(exe, args, {
      ...options, stdio:'ignore', detached:process.platform !== 'win32'
    });
    child.once('error', reject);
    child.once('spawn', () => { child.unref(); resolve(); });
  });
}

function readVideoProgress(stream, notify) {
  let ms=0;
  createInterface({input:stream}).on('line', line=>{
    // Both fields use microseconds, including the legacy out_time_ms.
    const match=/^out_time_(?:us|ms)=(\d+)$/.exec(line);
    if(match) ms=Math.max(ms,Math.floor(Number(match[1])/1000));
    if(line==='progress=continue' || line==='progress=end') notify(ms,line==='progress=end');
  });
}

async function invokePython(args, { cwd, env, worker = false, timeout = 120000, input, onProgress, onVideoProgress }) {
  const options = { cwd, env, windowsHide:true };
  const commands = pythonCommands(env.CAPTION_PYTHON);
  for (const [i, [exe, ...prefix]] of commands.entries()) {
    // The isolated Windows runtime ignores PYTHONUTF8. Keep its IPC pipes in UTF-8.
    const flags=args[0]==='-m' && args[1]==='caption_workbench' ? ['-B','-X','utf8'] : [];
    const command = [...prefix, ...flags, ...args];
    try {
      if (worker) return await startWorker(exe, command, options);
      const result = exec(exe, command, {
        ...options, encoding:'utf8', maxBuffer:64 * 1024 * 1024, timeout
      });
      if(onVideoProgress && result.child.stderr) {
        readVideoProgress(result.child.stderr,onVideoProgress);
      } else if(onProgress && result.child.stderr) {
        createInterface({input:result.child.stderr}).on('line',line=>{
          const counts=/^(\d+)\/(\d+)(?: batch=(\d+)| workers=(\d+))?$/.exec(line);
          if(counts) onProgress(Number(counts[1]),Number(counts[2]),Number(counts[3]||0),Number(counts[4]||0));
        });
      }
      // Pass review selections over a pipe, outside Windows command-line limits.
      if (input !== undefined && result.child.stdin) {
        result.child.stdin.on('error', error => {
          if (error.code !== 'EPIPE') result.child.kill();
        });
        result.child.stdin.end(input,'utf8');
      }
      return await result;
    } catch (error) {
      if(onVideoProgress && error.stderr) {
        // Only show diagnostics on failure, never a dump of FFmpeg's status.
        error.stderr=error.stderr.split(/\r?\n/).filter(line=>!/^\w+=/.test(line)).join('\n');
      }
      // Never repeat a command that started but failed (e.g. a paid translation).
      if (error.code !== 'ENOENT' || i === commands.length - 1) throw error;
    }
  }
}

function videoWatchdog(onStall, timeout=30*60*1000) {
  let last=-1, ended=false;
  let timer=setTimeout(onStall,timeout);
  return {
    progress(ms,finishing) {
      if(!ended && (ms>last || finishing)) {
        last=ms;
        ended=finishing;
        clearTimeout(timer);
        timer=setTimeout(onStall,timeout);
      }
    },
    stop(){ended=true;clearTimeout(timer)}
  };
}

module.exports = { pythonCommands, invokePython, videoWatchdog };
