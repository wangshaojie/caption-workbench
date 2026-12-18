<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { FolderOpen, Trash2 } from 'lucide-vue-next'
import { bridge } from './bridge'
import { cmd, notify, report, run } from './workbench'
type Info={directory:string;default:string;days:number;used:number;removable:number;freed:number;unavailable:number}
const info=ref<Info>()
const days=ref(0)
const folder=ref<{token:string|null;path:string}>()
function size(bytes:number) {
  if(bytes===0) return '0 B'
  const unit=Math.min(3,Math.floor(Math.log2(bytes)/10))
  return (bytes/1024**unit).toFixed(unit?1:0)+' '+['B','KiB','MiB','GiB'][unit]
}
onMounted(async()=>{
  try {
    info.value=await cmd<Info>('jobs-cache')
    days.value=info.value.days
  } catch(err) { report(err) }
})
async function choose() {
  const selected=await bridge.choose('cacheFolder')
  if(selected) folder.value=selected
}
async function clean() {
  if(!info.value || !confirm('清理已完成识别任务的音频和识别缓存？清理后无法复用这些中间文件，工程、字幕和模型都会保留。')) return
  info.value=await cmd<Info>('jobs-cache',{clean:true})
  notify('已释放 '+size(info.value.freed))
}
async function save() {
  if(!info.value || (!folder.value && info.value.days===days.value)) return
  info.value=await cmd<Info>('jobs-cache',{directory:folder.value?.token,reset:folder.value?.token===null,days:days.value})
  folder.value=undefined
}
defineExpose({save})
</script>
<template>
  <h2>存储与缓存</h2>
  <template v-if="info">
    <div class="between section">
      <b>识别缓存 · {{size(info.used)}}</b>
      <button type="button" class="outline" :disabled="!info.removable" @click="run(clean,'正在清理缓存')"><Trash2/>清理 {{size(info.removable)}}</button>
    </div>
    <p>只清理已完成任务的临时音频和识别数据。保留工程、模型、译文以及未完成任务的缓存。</p>
    <p class="warn" v-if="info.unavailable">有 {{info.unavailable}} 个任务的缓存目录无法访问，请检查权限。</p>
    <div class="between section">
      <b>新任务的缓存目录</b>
      <div class="row">
        <button type="button" class="link" @click="run(choose)"><FolderOpen/>选择缓存目录</button>
        <button type="button" @click="folder={token:null,path:info.default}">恢复默认</button>
      </div>
    </div>
    <code>{{folder?.path||info.directory}}</code>
    <p>在所选文件夹下建立专用子目录。已有任务继续使用原目录，可在这里统一清理。</p>
    <label class="field">自动清理已完成任务的缓存
      <select v-model.number="days">
        <option :value="0">关闭</option>
        <option v-for="d in [7,30,90]" :value="d">保留最近 {{d}} 天</option>
      </select>
    </label>
    <p>保存设置后，工作台将在每次启动时检查过期缓存。</p>
  </template>
</template>
<style scoped>
.section{margin:1.4em 0 .5em}
code{display:block;margin-bottom:.5em;background:var(--well);border-radius:5px;padding:.7em;overflow-wrap:anywhere;user-select:text}
</style>
