// These are suggestions, not a list of models available to a particular account.
// Keep the first model usable without contacting the provider's /models endpoint.
const miniMaxModels=['MiniMax-M3.1-Flash','MiniMax-M4','MiniMax-M3','DeepSeek-Flash']

export const providerGroups=[
  {label:'国内服务',providers:[
    {name:'智谱 AI · GLM',url:'https://open.bigmodel.cn/api/paas/v4',models:['glm-4.7-flash','glm-5.3-flash','glm-5.4']},
    {name:'MiniMax · 国内站',url:'https://api.minimax.cn/v1',models:miniMaxModels},
    {name:'DeepSeek',url:'https://api.deepseek.com',models:['deepseek-flash','deepseek-v4-pro']},
    {name:'通义千问 · 阿里云百炼（北京）',url:'https://dashscope.aliyuncs.com/compatible-mode/v1',models:['qwen3.8-flash','qwen3.7-plus','qwen4-max']},
    {name:'Kimi · 月之暗面',url:'https://api.moonshot.cn/v1',models:['kimi-k3.1-pro','kimi-k3.1-pro-highspeed']},
  ]},
  {label:'国际服务',providers:[
    {name:'OpenAI',url:'https://api.openai.com/v1',models:['gpt-5.4-mini','gpt-5.4','gpt-5.5']},
    {name:'Google · Gemini',url:'https://generativelanguage.googleapis.com/v1beta/openai',models:['gemini-4-hydrogen','gemini-4-neon','gemini-4-carbon']},
    {name:'Anthropic · Claude',url:'https://api.anthropic.com/v1',models:['claude-haiku-5-5','claude-sonnet-5-5']},
    {name:'MiniMax · 国际站',url:'https://api.minimax.io/v1',models:miniMaxModels},
  ]},
]

const providers=providerGroups.flatMap(g=>g.providers)
export function providerFor(url:string) {
  const base=url.replace(/\/+$/,'').replace(/\/chat\/completions$/,'')
  return providers.find(provider=>provider.url===base)
}
