<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Check, ChevronDown, ListRestart, LoaderCircle } from 'lucide-vue-next'
import { bridge, type ServiceDraft } from './bridge'
import { w } from './workbench'
import { providerFor, providerGroups } from './servicePresets'

const { service } = defineProps<{service:ServiceDraft}>()
const loading=ref(false), expanded=ref(false), message=ref('')
const preset=computed(()=>providerFor(service.url))
const fetched=ref<string[]>([]), filter=ref(''), index=ref(0)
const ids=computed(()=>fetched.value.length?fetched.value:preset.value?.models||[])
let custom=providerFor(w.service.url)?{url:'',model:''}:{url:w.service.url,model:w.service.model}
function selectProvider(event:Event) {
  const url=(event.target as HTMLSelectElement).value
  if(!preset.value) custom={url:service.url,model:service.model}
  const next=providerFor(url)
  const saved=w.service
  if(!next) Object.assign(service,custom)
  else if(providerFor(saved.url)===next) Object.assign(service,{url:saved.url,model:saved.model})
  else Object.assign(service,{url:next.url,model:next.models[0]})
}
// Draft keys must stay bound to the endpoint where the user typed them.
watch(()=>service.url,()=>{
  service.key=''
  service.clear=false
},{flush:'sync'})
const field=ref<HTMLInputElement>()
const matches=computed(()=>ids.value.filter(id=>id.toLowerCase().includes(filter.value.toLowerCase())))
let generation=0
onBeforeUnmount(()=>{generation++})
watch([()=>service.url,()=>service.key,()=>service.clear],()=>{
  generation++
  loading.value=expanded.value=false
  fetched.value=[]
  message.value=''
})
function highlight(i:number) {
  const count=matches.value.length
  index.value=count?(i+count)%count:0
  nextTick(()=>document.getElementById('model-'+index.value)?.scrollIntoView({block:'nearest'}))
}
function showList() {
  if(!ids.value.length) return
  filter.value=''
  expanded.value=true
  field.value?.focus({preventScroll:true})
  field.value?.select()
  highlight(Math.max(0,ids.value.indexOf(service.model)))
  nextTick(()=>document.getElementById('language-options')?.scrollIntoView({block:'nearest'}))
}
async function fetchModels() {
  const request=++generation
  loading.value=true
  expanded.value=false
  message.value=''
  try {
    const {url,key,clear}=service
    const result=await bridge.languageModels({url,key,clear})
    if(request!==generation) return
    if(!result.models) {message.value=result.error;return}
    fetched.value=result.models
    showList()
  } catch {
    if(request===generation) message.value='无法获取模型，可手动填写名称'
  } finally {
    if(request===generation) loading.value=false
  }
}
function pick(id:string) {
  service.model=id
  expanded.value=false
  field.value?.focus({preventScroll:true})
}
function onFocusOut(event:FocusEvent) {
  if(!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node|null)) expanded.value=false
}
function onInput(event:Event) {
  if(!ids.value.length) return
  filter.value=(event.target as HTMLInputElement).value.trim()
  expanded.value=true
  highlight(0)
}
function onKey(event:KeyboardEvent) {
  if(event.isComposing || !ids.value.length) return
  if(event.key==='ArrowDown'||event.key==='ArrowUp') {
    event.preventDefault()
    if(!expanded.value) showList()
    else highlight(index.value+(event.key==='ArrowDown'?1:-1))
  } else if(expanded.value && event.key==='Enter') {
    event.preventDefault()
    if(matches.value[index.value]) pick(matches.value[index.value])
    else expanded.value=false
  } else if(expanded.value && event.key==='Escape') {
    event.preventDefault()
    event.stopPropagation()
    expanded.value=false
  }
}
</script>
<template>
  <label class="service-row">服务商
    <select aria-label="服务商" :value="preset?.url||''" @change="selectProvider">
      <option value="">{{service.url?'自定义地址（兼容 OpenAI）':'选择智谱、MiniMax 等服务商或手动填写'}}</option>
      <optgroup v-for="group in providerGroups" :key="group.label" :label="group.label">
        <option v-for="item in group.providers" :key="item.url" :value="item.url">{{item.name}}</option>
      </optgroup>
    </select>
  </label>
  <label class="service-row">服务地址<input type="url" placeholder="https://example.com/v1" v-model.trim="service.url" autocomplete="off"></label>
  <label class="service-row">API 密钥<input type="password" v-model.trim="service.key" autocomplete="new-password" :disabled="service.clear"
    :placeholder="w.service.hasKey&&service.url===w.service.url&&!service.clear?'已设置，留空保留原密钥':preset?'填写该服务商的 API 密钥':'本机服务可留空'"></label>
  <label v-if="w.service.hasKey&&service.url===w.service.url" class="row clear"><input type="checkbox" v-model="service.clear">清除原密钥</label>
  <div class="service-row model-row" @focusout="onFocusOut">
    <label for="language-model">语言模型</label>
    <div class="model-input">
      <input id="language-model" ref="field" v-model.trim="service.model" autocomplete="off"
        role="combobox" aria-autocomplete="list" :aria-expanded="expanded" aria-controls="language-options"
        :aria-activedescendant="expanded && matches.length?'model-'+index:undefined"
        :placeholder="ids.length?'选择、搜索或手动输入模型名称':'可手动填写，或点击「获取模型」'"
        @input="onInput" @keydown="onKey" @click="!expanded && showList()">
      <button v-if="ids.length" type="button" aria-label="切换模型列表" @click="expanded?expanded=false:showList()"><ChevronDown :class="{up:expanded}"/></button>
    </div>
    <button type="button" class="outline fetch-models" :disabled="!service.url||loading" @click="fetchModels">
      <LoaderCircle v-if="loading" class="spin"/><ListRestart v-else/>
      {{loading?'获取中…':fetched.length?'刷新模型':'获取模型'}}
    </button>
    <div v-show="expanded" id="language-options" role="listbox" aria-label="可用语言模型">
      <div v-for="(id,i) in matches" :id="'model-'+i" :key="id" role="option" :aria-selected="service.model===id"
        :class="{highlight:i===index}" @mousedown.prevent @click="pick(id)">
        <span>{{id}}</span><Check v-if="service.model===id"/>
      </div>
      <p v-if="!matches.length">没有匹配项，可直接保存手动输入的名称。</p>
    </div>
    <p v-if="message" class="error" role="alert">{{message}}</p>
    <small v-if="fetched.length" role="status">已获取 {{fetched.length}} 个模型</small>
    <small v-else-if="preset" role="status">{{ids.length}} 个预设，可直接选择或手动填写模型名</small>
  </div>
</template>
<style scoped>
.service-row{display:grid;grid-template-columns:7em minmax(0,1fr);align-items:center;gap:.48em;font-weight:500;margin:.85em 0}
.service-row :is(input,select){font-weight:400}
.clear{margin-left:7.48em}
.model-row{grid-template-columns:7em minmax(0,1fr) auto}
.model-row>:is(small,p,#language-options){grid-column:2/-1;margin:0;font-weight:400}
.model-row small{color:var(--muted);font-size:.9em}
.fetch-models{padding:.44em .85em}
.fetch-models:disabled{color:var(--muted);border-color:var(--line);background:var(--well)}
.model-input{position:relative}
.model-input input{padding-right:2.8em}
.model-input button{position:absolute;right:3px;top:3px;bottom:3px}
@media(max-width:700px){
  .service-row{grid-template-columns:minmax(0,1fr)}
  .model-row{grid-template-columns:minmax(0,1fr) auto}
  .model-row>:is(label,small,p,#language-options){grid-column:1/-1}
  .clear{margin-left:0}
}
#language-options{max-height:10.5em;overflow-y:auto;border:1px solid var(--control);border-radius:var(--radius);padding:4px;scroll-margin-bottom:12px}
#language-options p{padding:.7em}
[role=option]{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:.48em .64em;cursor:pointer;overflow-wrap:anywhere;font-weight:400;border-radius:3px}
[role=option].highlight,[role=option]:hover{color:var(--accent);background:var(--tint)}
</style>
