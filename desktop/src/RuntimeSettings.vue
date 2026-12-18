<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Check, Download, FolderOpen, ChevronDown } from 'lucide-vue-next'
import RefreshButton from './RefreshButton.vue'
import InstallPath from './InstallPath.vue'
import { bridge, type RuntimeGroup } from './bridge'
import { w,componentMirror,modelSource,download,modelSize,runtimeInfo as info,runtimeNames,runtimeTask,refreshRuntime,
  runtimeFocus,waitingMedia,run,installComponent,report } from './workbench'

const details=ref(false)
const selected=ref<RuntimeGroup>(runtimeFocus.value||'media')
const links=ref<string[]>([])
const descriptions={
  media:'读取音视频、检查音轨、导出成片',
  asr:'语音识别，模型在「识别模型」中下载',
  inference:'中英离线翻译，与 faster-whisper 共用',
}
const order=computed(()=>Object.keys(runtimeNames).sort((a,b)=>
  Number(b===runtimeFocus.value)-Number(a===runtimeFocus.value)) as RuntimeGroup[])
const missing=computed(()=>order.value.filter(key=>info.value?.groups[key].source==='missing'))
watch([selected,componentMirror,details,info],async (_,__,onCleanup)=>{
  links.value=[]
  if(!details.value||!info.value) return
  if(!missing.value.includes(selected.value)) {
    if(missing.value[0]) selected.value=missing.value[0]
    return
  }
  let active=true
  onCleanup(()=>{active=false})
  try {
    const urls=await bridge.runtimeLinks(selected.value,componentMirror.value)
    if(active) links.value=urls
  } catch(err){if(active) report(err)}
})
</script>
<template>
  <div class="between">
    <h2>运行环境</h2>
    <RefreshButton :refresh="refreshRuntime"/>
  </div>
  <template v-if="info">
    <p v-if="waitingMedia" class="pending">已选「{{waitingMedia.item.name}}」。首次导入需要媒体工具，安装后会继续打开这个文件。</p>
    <p v-else class="intro">只安装需要的组件。下载完成后自动校验，无需重启。</p>
    <InstallPath label="运行组件目录" :path="info.home"/>
    <p v-if="info.warning" class="warn">{{info.warning}}</p>
    <p v-if="!info.supported" class="warn">此环境请按源码说明安装依赖。自动安装支持 Windows x64 和 Python 3.12。</p>
    <div v-for="key in order" :key="key" class="entry" :class="{focus:key===runtimeFocus&&info.groups[key].source==='missing'}">
      <div><b>{{runtimeNames[key]}}</b><p>{{descriptions[key]}}</p>
        <small v-if="key==='asr' && info.groups.inference.source==='missing'">下载量已包含离线推理组件</small>
      </div>
      <span v-if="info.groups[key].source!=='missing'" class="ok"><Check/>{{info.groups[key].source==='local'?'本机已有':'已安装'}}</span>
      <button v-else-if="info.supported" type="button" class="outline" :disabled="!!download.id"
        @click="run(()=>installComponent(key))" :aria-label="'安装'+runtimeNames[key]">
        <Download/>{{runtimeTask.failed===key?'重试':key==='media'&&waitingMedia?'安装并导入':'安装'}} · {{modelSize(info.groups[key].size)}}
      </button>
      <span v-else class="warn">未安装</span>
    </div>
    <div class="base">
      <span>Python {{info.python}} · {{info.managed?'内置':'本机'}}</span>
      <span>whisper.cpp · {{info.cpp==='builtin'?'内置':info.cpp==='custom'?'本机已有':'未找到'}}</span>
    </div>
    <div class="sources">
      <label>组件下载源<select v-model="componentMirror">
        <option value="auto">自动 · 国内镜像优先</option>
        <option value="tsinghua">清华镜像</option>
        <option value="aliyun">阿里云镜像</option>
        <option value="official">PyPI 官方源</option>
      </select></label>
      <label>识别模型下载源<select v-model="modelSource">
        <option value="auto">自动 · 国内优先</option>
        <option value="modelscope">魔搭 ModelScope</option>
        <option value="mirror">HF Mirror</option>
        <option value="official">Hugging Face</option>
      </select></label>
    </div>
    <p>下载源立即生效。自动模式会先试魔搭 ModelScope（仅 faster-whisper 模型），再依次尝试 HF Mirror 和 Hugging Face，连接或校验失败后自动换下一个源。</p>
    <button v-if="info.supported" class="link manual" type="button" @click="details=!details" :aria-expanded="details">
      组件目录与手动安装<ChevronDown/>
    </button>
    <div v-if="details" class="guide">
      <template v-if="missing.length">
        <label>选择组件<select v-model="selected">
          <option v-for="key in missing" :value="key">{{runtimeNames[key]}}</option>
        </select></label>
        <p>复制下方链接，在可联网的电脑上逐个下载。保留文件名，不用解压。将全部 .whl 文件放进「手动安装目录」后点击校验并安装。</p>
        <textarea readonly aria-label="组件下载链接" rows="3" :value="links.join('\n')" @focus="($event.target as HTMLTextAreaElement).select()"/>
        <div class="between">
          <button type="button" @click="bridge.openRuntimeFolder().catch(report)"><FolderOpen/>打开手动安装目录</button>
          <button type="button" class="outline" :disabled="!links.length||!!download.id" @click="run(()=>installComponent(selected,true))">校验并安装</button>
        </div>
      </template>
      <p v-else>所有运行组件均可用。</p>
    </div>
  </template>
  <p v-else-if="!w.error">正在检查本机组件…</p>
</template>
<style scoped>
.intro,.pending{margin:8px 0 10px}
.pending{color:var(--accent);overflow-wrap:anywhere}
.entry{display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid var(--line);padding:12px 0}
.entry.focus b{color:var(--accent)}
.entry p,.sources+p{margin:4px 0 0}
.entry small,.base{color:var(--muted)}
.entry button,.ok{flex-shrink:0;white-space:nowrap}
.ok{display:flex;gap:.35em;align-items:center;color:var(--good)}
.base,.sources{display:flex;gap:1.25em;margin-top:14px;flex-wrap:wrap}
.sources label,.guide label{display:grid;gap:6px;flex:1;min-width:155px}
.manual{margin-top:10px}
.guide{padding:12px 15px;background:var(--well);border-radius:5px;display:grid;gap:10px}
textarea{user-select:text;width:100%;font-size:12px;overflow-wrap:anywhere}
</style>
