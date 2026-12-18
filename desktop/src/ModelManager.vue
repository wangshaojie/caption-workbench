<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, ChevronDown, Download, ExternalLink, FolderOpen, LoaderCircle, RotateCw, X } from 'lucide-vue-next'
import RefreshButton from './RefreshButton.vue'
import { bridge, type Engine, type StorageChange } from './bridge'
import ModelStorage from './ModelStorage.vue'
import InstallPath from './InstallPath.vue'
import { runtimeInfo,showRuntime } from './workbench'
import { w, models, modelSize, modelKey, engines, sourceNames, download, downloadModel, refreshModels, report } from './workbench'
const tab=defineModel<Engine>('tab',{required:true})
const storage=defineModel<StorageChange|null>('storage',{required:true})
const { defaults }=defineProps<{defaults:{engine:Engine;defaultModel:string;cppModel:string}}>()
const emit=defineEmits<{choose:[engine:Engine,id:string]}>()
const catalog=computed(()=>w.catalogs[tab.value])
const selected=computed(()=>defaults.engine===tab.value?defaults[modelKey(tab.value)]:'')
const cpp=computed(()=>tab.value==='whisper.cpp')
const directory=computed(()=>w.locations?.directories[tab.value]||'')
const manual=ref(false)
const example=ref('small')
const checked=ref(false)
const busyHere=computed(()=>download.engine===tab.value&&download.id)
async function check() {
  checked.value=false
  await refreshModels()
  checked.value=true
}
</script>
<template>
  <div class="between">
    <h2>识别模型</h2>
    <div class="tools" v-if="!storage">
      <button type="button" class="link" @click="bridge.openModelDirectory(tab).catch(report)" :title="directory"><FolderOpen/>打开模型目录</button>
      <RefreshButton :refresh="check"/>
    </div>
  </div>
  <ModelStorage v-model="storage"/>
  <template v-if="!storage">
  <div class="tabs engine" role="group" aria-label="模型所属引擎">
    <button type="button" v-for="engine in engines" :key="engine" :aria-pressed="tab===engine" @click="tab=engine;checked=false">
      {{engine}}<LoaderCircle v-if="download.id&&download.engine===engine" class="spin"/>
    </button>
  </div>
  <div class="between intro">
    <p v-if="cpp">{{w.locations?.runtime==='builtin'?'内置 CPU 引擎':w.locations?.runtime==='custom'?'已找到 whisper-cli':'未找到 whisper-cli'}} · GGML 单文件</p>
    <p v-else>CTranslate2 模型文件夹{{catalog.tiny?.source==='builtin'?' · Tiny 已内置':''}}</p>
    <button type="button" class="link" :aria-expanded="manual" @click="manual=!manual">手动安装说明<ChevronDown :class="{up:manual}"/></button>
  </div>
  <InstallPath label="模型下载目录" :path="directory"/>
  <p v-if="cpp&&w.locations?.runtime==='missing'" class="warn">运行时还需安装 whisper-cli。将其加入 PATH 或设置 CAPTION_WHISPER_CLI 后重启应用。</p>
  <button type="button" class="link" v-if="!cpp&&runtimeInfo?.groups.asr.source==='missing'" @click="showRuntime('asr')">还需安装 faster-whisper 引擎 · 前往运行环境</button>
  <div v-if="manual&&catalog[example]" class="guide">
    <div class="between">
      <label>查看放置示例
        <select v-model="example" aria-label="手动安装示例"><option v-for="(label,id) in models" :key="id" :value="id">{{label}}</option></select>
      </label>
      <button type="button" class="link" @click="bridge.openModelPage(tab,example).catch(report)">打开下载页<ExternalLink/></button>
    </div>
    <p v-if="cpp">从 Hugging Face 的 ggerganov/whisper.cpp 下载多语言版 <b>{{catalog[example].entry}}</b>，直接放入上方目录，保留文件名，无需新建子文件夹。</p>
    <p v-else>在上方目录新建 <b>{{example}}</b> 文件夹。将 Hugging Face 的 Systran/faster-whisper-{{example}} 中以下文件直接放入该文件夹。</p>
    <code v-if="!cpp">{{catalog[example].files.join('、')}}</code>
    <p>放好后点「刷新」。其他版本{{cpp?'或量化模型':''}}可在「生成字幕 → 高级设置 → {{cpp?'选择本地模型文件':'本地模型目录'}}」直接选择。</p>
  </div>
  <p role="status" v-if="checked">已刷新，发现 {{Object.values(catalog).filter(item=>item.ready).length}} 个可用模型。</p>
  <div v-if="!Object.keys(catalog).length" class="row" role="status"><LoaderCircle class="spin"/>检查本地模型…</div>
  <ul v-else>
    <li v-for="(label,id) in models" :key="id" :title="catalog[id].path" :class="{chosen:id===selected&&catalog[id].ready}">
      <div class="model-info">
        <b>{{label}}</b>
        <small>
          <span v-if="busyHere===id" role="status">正在下载 {{Math.floor(100*download.received/catalog[id].size)}}% · {{modelSize(download.received)}} / </span>
          <span v-else :class="{warn:catalog[id].source==='incomplete'}">{{sourceNames[catalog[id].source]}} · </span>{{modelSize(catalog[id].size)}}
        </small>
        <progress v-if="busyHere===id" :aria-label="label+' 下载进度'" :value="download.received" :max="catalog[id].size"/>
      </div>
      <button type="button" class="outline" v-if="busyHere===id" @click="bridge.cancelDownload().catch(report)"><X/>取消下载</button>
      <template v-else-if="catalog[id].ready">
        <span v-if="id===selected" class="current"><Check/>默认模型</span>
        <button type="button" class="outline" v-else @click="emit('choose',tab,id)" :aria-label="'将 '+label+' 设为默认'">设为默认</button>
      </template>
      <button type="button" v-else-if="catalog[id].source==='incomplete'" class="outline" @click="bridge.openModelDirectory(tab).catch(report)">检查文件</button>
      <button type="button" v-else class="outline get" @click="downloadModel(tab,id)" :disabled="!!download.id"
        :aria-label="(download.engine===tab&&download.failed===id?'重试下载 ':'下载 ')+label">
        <template v-if="download.engine===tab&&download.failed===id"><RotateCw/>重试</template>
        <template v-else><Download/>下载</template>
      </button>
      <InstallPath v-if="busyHere===id||catalog[id].source==='cache'" :label="busyHere===id?'保存到':'缓存位置'" :path="catalog[id].path"/>
      <p class="error" role="alert" v-if="download.engine===tab&&download.failed===id&&!catalog[id].ready">{{download.error}}</p>
      <p class="warn" v-else-if="catalog[id].source==='incomplete'">请检查 {{catalog[id].entry}}，补全或移出后刷新。已有文件不会被覆盖。</p>
    </li>
  </ul>
  <p class="note">点击下载后获取模型，可在「运行环境」切换下载源。设为默认并保存后，会一起切换识别引擎。</p>
  </template>
</template>
<style scoped>
.tools,.guide label{display:flex;align-items:center;gap:.9em}
.tools button{font-size:.9em}
.engine{margin-bottom:.55em}
.engine button{font-weight:500}
.intro{margin:0 0 .35em}
.intro .link{padding:.25em 0}
.guide{padding:.85em 1em;display:grid;gap:.5em;margin-bottom:.8em;background:var(--well);font-size:.92em}
.guide code{overflow-wrap:anywhere;user-select:all;color:var(--text);font: .95em/1.5 Consolas,monospace}
.guide select{width:auto;padding-block:.25em}
ul{list-style:none;margin:0;padding:0;display:grid}
li{display:grid;grid-template-columns:1fr auto;align-items:center;gap:.4em 1em;border-top:1px solid var(--line);padding:.44em .12em}
li.chosen b{color:var(--ink)}
small{margin:0;font-size:.86em}
li button,.current{display:inline-flex;align-items:center;justify-content:center;min-width:7em;padding:.38em .8em;font-size:.92em}
.current{color:var(--good);gap:.4em}
.get:enabled{color:var(--text)}
li p,li .install-path{grid-column:1/-1}
progress{display:block;margin-top:.25em}
.note{margin-top:.7em}
.model-info{display:flex;align-items:center;gap:.3em .75em;flex-wrap:wrap}
.model-info b{min-width:10em;font-weight:500}
</style>
