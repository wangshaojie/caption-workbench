const { app, safeStorage } = require('electron');
const { join } = require('node:path');
const { readFile } = require('node:fs/promises');
const { saveSettingsFile } = require('./settings-file.cjs');
const { connection, validateEndpoint, getLanguageModels } = require('./language-models.cjs');

const file = () => join(app.getPath('userData'), 'language-service.bin');
let current;
let persistent = false;

function validate({ url, model, key }) {
  if (typeof model !== 'string' || model.length > 8192 || /[\r\n\0]/.test(model))
    throw Error('服务设置含无效字符');
  if (url === '' && !model && key === '') return;
  validateEndpoint({url,key});
  if (!model) throw Error('请填写语言模型名称');
}

async function load() {
  if (current) return current;
  persistent = await safeStorage.isAsyncEncryptionAvailable().catch(() => false);
  if (persistent) {
    try {
      const { result } = await safeStorage.decryptStringAsync(await readFile(file()));
      const saved = JSON.parse(result);
      validate(saved);
      current = saved;
    } catch (e) {
      if (e.code !== 'ENOENT') {
        current = {url:'',model:'',key:''};
        throw Error('无法读取本机加密设置，请重新配置语言服务');
      }
    }
  }
  current ??= {url:process.env.CAPTION_LLM_BASE_URL || '', model:process.env.CAPTION_LLM_MODEL || '',
    key:process.env.CAPTION_LLM_API_KEY || ''};
  return current;
}

async function settings(input) {
  const previous = await load();
  if (input) {
    const next = { ...connection(input,previous), model:input.model };
    validate(next);
    if (persistent) {
      const data = await safeStorage.encryptStringAsync(JSON.stringify(next));
      try {
        await saveSettingsFile(file(), data);
      } catch (error) {
        const message = error.code === 'ENOSPC' ? '磁盘空间不足' : '请检查设置目录的写入权限和文件占用';
        throw Error('语言服务设置未保存，'+message+'（'+(error.code || '写入失败')+'）');
      }
    }
    current = next;
  }
  const { url, model, key } = current;
  let ready = !!url;
  try { validate(current); } catch { ready = false; }
  return { url, model, ready, persistent, hasKey:!!key };
}

async function languageEnv(draft) {
  const previous = await load();
  const service = draft ? { ...connection(draft,previous), model:draft.model } : previous;
  validate(service);
  if (!service.url) throw Error('请先填写服务地址和语言模型名称');
  return { CAPTION_LLM_BASE_URL:service.url, CAPTION_LLM_MODEL:service.model, CAPTION_LLM_API_KEY:service.key };
}
async function listLanguageModels(input) {
  return getLanguageModels(connection(input, await load()));
}
module.exports = { settings, languageEnv, listLanguageModels };
