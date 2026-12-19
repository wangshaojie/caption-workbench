<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CircleAlert, CircleCheck, LoaderCircle, PlugZap, Play } from 'lucide-vue-next'
import { bridge, type ServiceDraft, type TranslationTestResult } from './bridge'
import { languages, languageError, packFor, w, type TranslationMode } from './workbench'

const props=defineProps<{provider:TranslationMode;target:string;service?:ServiceDraft;secondary?:boolean;email?:string}>()
const busy=ref(false)
const result=ref<TranslationTestResult>()
const feedback=ref<HTMLElement>()
watch(feedback,element=>element?.scrollIntoView({block:'nearest'}),{flush:'post'})
const offline=computed(()=>props.provider==='offline')
const label=computed(()=>offline.value?'测试翻译':props.secondary?'测试大模型':'测试连接')
const elapsed=computed(()=>{
  const ms=result.value?.elapsedMs
  if(ms===undefined) return ''
  return ms>=1000?(ms/1000).toFixed(2)+' 秒':ms+' 毫秒'
})
let revision=0
watch([()=>props.target,()=>props.provider,()=>props.service,()=>props.email,
  ()=>offline.value&&w.catalogs.translation[packFor(props.target)]?.source],()=>{
  revision++
  busy.value=false
  result.value=undefined
},{deep:true})
async function test() {
  if(busy.value) return
  const id=++revision
  busy.value=true
  result.value=undefined
  try {
    const draft=props.provider==='llm'&&props.service?{...props.service}:undefined
    const reply=await bridge.testTranslation(props.provider,props.target,draft,props.provider==='online'?props.email:undefined)
    if(id===revision) result.value=reply
  } catch {
    if(id===revision) result.value={error:'无法启动测试，请重新打开工作台后重试'}
  } finally {
    if(id===revision) busy.value=false
  }
}
</script>
<template>
  <div class="translation-test">
    <div class="test-row">
      <button type="button" class="outline" :disabled="busy" @click="test">
        <LoaderCircle v-if="busy" class="spin"/><Play v-else-if="offline"/><PlugZap v-else/>
        {{busy?'测试中…':label}}
      </button>
      <p>用固定示例翻译成{{languages[target]||target}}。{{offline?'仅在本机运行。':provider==='llm'?'可能产生费用。':'会消耗少量额度。'}}</p>
    </div>
    <div ref="feedback" v-if="result" class="result" :class="{failed:'error' in result}" :role="'error' in result?'alert':'status'">
      <div class="between">
        <b v-if="'error' in result"><CircleAlert/>测试失败</b>
        <b v-else><CircleCheck/>{{offline?'翻译成功':'连接成功'}}</b>
        <span v-if="elapsed">耗时 {{elapsed}}</span>
      </div>
      <p v-if="'error' in result">{{languageError(result.error)}}</p>
      <p v-else>{{result.original}} → {{result.translated}}</p>
    </div>
  </div>
</template>
<style scoped>
.translation-test{margin:.85em 0 .4em}
.test-row{display:flex;gap:.85em;align-items:center}
button{font-size:.92em;padding:.52em .85em;flex:none}
.result{scroll-margin-bottom:.75em;margin-top:.7em;padding:.4em 0;color:var(--good);font-size:.9em}
.result.failed{color:var(--error)}
.result b{display:flex;align-items:center;gap:.4em}
.result p{margin:.25em 0 0;color:inherit;max-height:7em;overflow:auto;user-select:text}
</style>
