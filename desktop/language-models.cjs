function connection(input, previous) {
  const { url } = input;
  // A stored key may only be reused at the exact endpoint it was saved for.
  const key = input.clear || !url ? '' : input.key || (url === previous.url ? previous.key : '');
  return { url, key };
}

function validateEndpoint({url, key}) {
  if (![url,key].every(x => typeof x === 'string' && x.length <= 8192 && !/[\r\n\0]/.test(x)))
    throw Error('服务设置含无效字符');
  let endpoint;
  try { endpoint = new URL(url); } catch { throw Error('请填写完整的服务地址'); }
  const local = ['localhost','127.0.0.1','[::1]'].includes(endpoint.hostname);
  if ((endpoint.protocol !== 'https:' && !(local && endpoint.protocol === 'http:')) ||
      endpoint.username || endpoint.password || endpoint.search || endpoint.hash || url.includes('\\'))
    throw Error('远程地址需要 HTTPS，地址中不能带密钥或查询参数');
  if (!local && !key) throw Error('远程服务需要 API 密钥');
  return endpoint;
}

async function getLanguageModels(service) {
  const endpoint = validateEndpoint(service);
  endpoint.pathname = endpoint.pathname.replace(/\/+$/, '').replace(/\/chat\/completions$/, '') + '/models';
  const headers = {Accept:'application/json'};
  if (service.key) headers.Authorization = 'Bearer ' + service.key;
  const signal = AbortSignal.timeout(12000);
  let response;
  try {
    response = await fetch(endpoint, {headers, redirect:'manual', signal});
  } catch {
    throw Error(signal.aborted ? '获取模型超时，请稍后重试' : '无法连接服务，请检查服务地址和网络');
  }
  if (!response.ok) {
    await response.body?.cancel().catch(()=>{});
    const code = response.status;
    if (code === 401 || code === 403) throw Error('请检查 API 密钥和模型列表访问权限');
    if (code === 404 || code === 405) throw Error('未找到模型列表，请检查地址是否需要 /v1，或手动填写模型名称');
    if (code === 429) throw Error('请求过于频繁，请稍后重试');
    if (code >= 300 && code < 400) throw Error('服务要求重定向，请填写最终服务地址');
    throw Error('获取模型失败（HTTP '+code+'），可手动填写模型名称');
  }

  let body;
  try {
    const chunks = [];
    let size = 0;
    for await (const chunk of response.body) {
      size += chunk.length;
      if (size > 2 * 1024 * 1024) throw Error();
      chunks.push(chunk);
    }
    body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw Error(signal.aborted ? '获取模型超时，请稍后重试' : '无法解析模型列表，可手动填写模型名称');
  }
  const items = Array.isArray(body) ? body : body?.data ?? body?.models;
  if (!Array.isArray(items)) throw Error('服务返回的列表格式不受支持，可手动填写模型名称');
  const ids = items.map(x=>typeof x === 'string' ? x : x?.id ?? x?.name)
    .filter(x=>typeof x === 'string' && x.length<=512 && !/[\x00-\x1f\x7f]/.test(x))
    .map(x=>x.trim()).filter(Boolean);
  if (!ids.length) throw Error('没有可选模型，请检查账户权限或手动填写模型名称');
  return [...new Set(ids)].sort((a,b)=>a.localeCompare(b));
}

module.exports = { connection, validateEndpoint, getLanguageModels };
