const test = require('node:test');
const assert = require('node:assert/strict');
const {connection, getLanguageModels} = require('../language-models.cjs');

const saved = {url:'https://service.test/v1',key:'saved-value'};
test('only reuse a stored credential for its original URL',()=>{
  assert.equal(connection({url:saved.url,key:''},saved).key,saved.key);
  assert.equal(connection({url:saved.url,key:'edited'},saved).key,'edited');
  assert.equal(connection({url:saved.url,clear:true},saved).key,'');
  assert.equal(connection({url:'https://other.test/v1'},saved).key,'');
});

test('model discovery preserves path prefixes and accepts the complete chat URL',async t=>{
  const fetch=t.mock.method(global,'fetch',async (url,opts)=>{
    assert.equal(url.href,'https://service.test/api/v1/models');
    assert.equal(opts.headers.Authorization,'Bearer saved-value');
    assert.equal(opts.redirect,'manual');
    return Response.json({data:[{id:'model-b'},{id:'model-a'},null,{id:'model-b'},{id:'   '},{id:13}]});
  });
  for (const suffix of ['/','/chat/completions/','']) {
    const ids=await getLanguageModels({...saved,url:'https://service.test/api/v1'+suffix});
    assert.deepEqual(ids,['model-a','model-b']);
  }
  assert.equal(fetch.mock.callCount(),3);
});

test('local service can list models without API key',async t=>{
  t.mock.method(global,'fetch',async(url,opts)=>{
    assert.equal(url.href,'http://127.0.0.1:8080/models');
    assert.equal(opts.headers.Authorization,undefined);
    return Response.json({models:[{name:'local'}]});
  });
  assert.deepEqual(await getLanguageModels({url:'http://127.0.0.1:8080',key:''}),['local']);
});

test('reject invalid endpoints before issuing a request',async t=>{
  const fetch=t.mock.method(global,'fetch',async()=>{throw Error()});
  for (const url of ['http://service.test','file:///app','https://name@service.test','https://service.test?secret=1']) {
    await assert.rejects(getLanguageModels({...saved,url}),/HTTPS/);
  }
  await assert.rejects(getLanguageModels({...saved,key:''}),/密钥/);
  assert.equal(fetch.mock.callCount(),0);
});

test('reject redirects, HTTP failures and invalid or empty model lists without echoing response bodies',async t=>{
  let response;
  t.mock.method(global,'fetch',async()=>response);
  for(const [body,status,pattern] of [
    ['secret',302,/重定向/],['secret',401,/密钥/],['secret',404,/手动/],['secret',429,/频繁/],
    ['secret',500,/500/],['not-json',200,/解析/],['{}',200,/格式/],['{"data":[]}',200,/没有可选模型/],
  ]) {
    response=new Response(body,{status});
    await assert.rejects(getLanguageModels(saved),err=>pattern.test(err.message)&&!err.message.includes('secret'));
  }
});
