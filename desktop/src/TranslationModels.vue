<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, ChevronDown, Download, ExternalLink, FolderOpen, X } from 'lucide-vue-next'
import RefreshButton from './RefreshButton.vue'
import InstallPath from './InstallPath.vue'
import { bridge } from './bridge'
import { runtimeInfo,showRuntime } from './workbench'
import { w, packs, packFor, download, downloadModel, modelSize, refreshModels, report, notify } from './workbench'

defineProps<{target:string;pending:boolean}>()
defineEmits<{select:[lang:string]}>()
const manual=ref(false)
const catalog=computed(()=>w.catalogs.translation)
const here=computed(()=>download.engine==='translation')
const open=()=>bridge.openModelDirectory('translation').catch(report)
async function check(){
  await refreshModels()
  notify('已刷新离线翻译包')
}
</script>
<template>
  <div class="between intro">
    <b>中英离线翻译包</b>
    <div>
      <button type="button" class="link" @click="open"><FolderOpen/>打开目录</button>
      <RefreshButton :refresh="check" :disabled="!!download.id"/>
    </div>
  </div>
  <p>按翻译方向下载。字幕留在本机，断网也能翻译。</p>
  <InstallPath label="翻译包下载目录" :path="w.locations?.directories.translation"/>
  <button type="button" class="link" v-if="runtimeInfo?.groups.inference.source==='missing'" @click="showRuntime('inference')">还需安装离线推理组件 · 前往运行环境</button>
  <p class="warn" v-if="pending">请先保存模型存储位置，再下载翻译包。</p>
  <p class="warn" v-if="!packFor(target)">请把目标语言改为中文或英语。</p>
  <div class="package" v-for="(info,id) in catalog" :key="id" :class="{active:id===packFor(target)}">
    <div class="between">
      <b>{{packs[id]}} <span v-if="id===packFor(target)">当前方向</span></b>
      <button v-if="here&&download.id===id" type="button" class="outline" @click="bridge.cancelDownload().catch(report)"><X/>取消下载</button>
      <div class="row installed" v-else-if="info.ready">
        <span class="ready"><Check/>已安装</span>
        <button type="button" class="link" v-if="id!==packFor(target)" @click="$emit('select',id.split('_')[1])">使用此方向</button>
      </div>
      <button v-else-if="info.source==='incomplete'" type="button" class="outline" @click="open">检查文件</button>
      <button v-else type="button" class="outline" :disabled="!!download.id||pending" :aria-label="'下载 '+packs[id]+' 翻译包'"
        @click="downloadModel('translation',id)"><Download/>{{here&&download.failed===id?'重试':'下载'}} · {{modelSize(info.size)}}</button>
    </div>
    <template v-if="here&&download.id===id">
      <progress :value="download.received" :max="info.size" aria-label="翻译包下载进度"/>
      <small role="status">{{Math.floor(download.received/info.size*100)}}% · {{modelSize(download.received)}} / {{modelSize(info.size)}}</small>
      <InstallPath label="保存到" :path="info.path"/>
    </template>
    <InstallPath v-else-if="info.source==='cache'" label="缓存位置" :path="info.path"/>
    <p role="alert" class="error" v-else-if="here&&download.failed===id&&!info.ready">{{download.error}}</p>
    <p class="warn" v-else-if="info.source==='incomplete'">文件大小不符，请移出 {{info.entry}} 后重新下载。</p>
  </div>
  <button class="link manual" type="button" :aria-expanded="manual" @click="manual=!manual">手动安装说明<ChevronDown :class="{up:manual}"/></button>
  <div v-if="manual" class="guide">
    <p>点击文件名从 Argos 下载，保留原文件名，直接放入上方翻译包下载目录，无需解压。放好后点「刷新」。</p>
    <button v-for="(info,id) in catalog" :key="id" type="button" class="link" @click="bridge.openModelPage('translation',id).catch(report)">
      {{info.entry}}<ExternalLink/>
    </button>
    <p>翻译包来自 Argos Translate 1.9，基于 OPUS-MT（Jörg Tiedemann、Santhosh Thottingal，CC BY 4.0）。</p>
  </div>
</template>
<style scoped>
.intro{margin-top:1em}
.intro button,.package button{font-size:.9em}
.intro .link{margin-right:.8em}
.package{border-bottom:1px solid var(--line);padding:.6em 0}
.package b{font-weight:500}
.package b span{color:var(--accent);font-size:.8em;font-weight:500;margin-left:.45em}
.package button{padding:.48em .82em;min-width:9em}
.package button:disabled{color:var(--muted)}
.ready{display:flex;align-items:center;gap:.4em;color:var(--good);font-size:.9em;min-height:2.6em}
.package .installed{margin:0}
.installed button{min-width:0}
.manual{margin-top:.3em}
.guide{background:var(--well);padding:.8em;margin-top:.2em}
.guide button{font-size:.86em;margin-right:1em}
</style>
