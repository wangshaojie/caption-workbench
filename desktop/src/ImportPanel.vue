<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { ArrowRight, ChevronDown, FileText, FolderOpen, Plus, Captions, ChevronRight } from 'lucide-vue-next'
import { bridge, type RecentProject } from './bridge'
import { w, go, locked, dropMedia, importMedia, openProject, showModal } from './workbench'

const dragging=ref(false)
const projects=ref<RecentProject[]>([])
const expanded=ref(localStorage.getItem('hide-recent')!=='1')
const time=new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})
function toggleRecent() {
  expanded.value=!expanded.value
  localStorage.setItem('hide-recent',expanded.value?'0':'1')
}
function shortcut(e:KeyboardEvent) {
  if(w.modal || locked.value || e.repeat || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return
  if(e.code==='KeyI') {e.preventDefault();void importMedia()}
  if(e.code==='KeyO') {e.preventDefault();void openProject('project')}
}
onMounted(async()=>{
  window.addEventListener('keydown',shortcut)
  try { projects.value=(await bridge.recent()).filter(item=>item.name!==w.project?.name) }
  catch { /* Opening a project manually remains available if its folder is unavailable. */ }
})
onUnmounted(()=>window.removeEventListener('keydown',shortcut))
</script>

<template>
  <section class="import-page" :class="{dragging}" @dragover.prevent="dragging=!locked"
    @dragleave.self="dragging=false" @drop.prevent="dragging=false;dropMedia($event)">
    <div v-if="w.state||w.media" class="resume">
      <span>{{w.state?'当前工程':'当前视频'}}　{{w.state?w.project?.name:w.media?.name}}</span>
      <button class="link" :disabled="locked" @click="go(w.state?'style':'recognize')">
        {{w.state?'返回校对与样式':'返回生成字幕'}}<ArrowRight/>
      </button>
    </div>
    <div class="dropzone">
      <div class="finder" aria-hidden="true"><i/><i/><i/><i/></div>
      <img class="import-logo" src="/icons/icon_256x256.png" alt="" draggable="false">
      <h2>{{dragging?'松开以导入':'拖放视频到这里'}}</h2>
      <p>支持 MP4、MOV、MKV、WebM 等视频和音频文件</p>
      <div class="import-actions">
        <button class="primary" @click="importMedia()" :disabled="locked" title="Ctrl + I" aria-keyshortcuts="Control+i">
          <Plus/>{{w.media?'更换视频':'导入视频'}}
        </button>
        <button class="outline" :disabled="locked" @click="showModal('import')" title="打开 SRT、VTT 或带时间戳的原稿">
          <FileText/>导入字幕
        </button>
      </div>
    </div>
    <div class="library">
      <div class="between">
        <button v-if="projects.length" class="recent-toggle" :aria-expanded="expanded" @click="toggleRecent">
          <ChevronDown :class="{closed:!expanded}"/>最近工程
        </button>
        <p v-else>{{w.state?'可继续编辑其他本机工程':'生成字幕后，自动保存的工程会显示在这里'}}</p>
        <button aria-label="打开工程" :disabled="locked" aria-keyshortcuts="Control+o" @click="openProject('project')">
          <FolderOpen/>打开工程<kbd>Ctrl + O</kbd>
        </button>
      </div>
      <div v-if="projects.length && expanded" class="recent-list">
        <button v-for="item in projects" :key="item.name" :title="item.name" :disabled="locked" @click="openProject('project',item.name)">
          <Captions/><span>{{item.title}}</span><time>{{time.format(item.modified)}}</time><ChevronRight/>
        </button>
      </div>
    </div>
  </section>
</template>
