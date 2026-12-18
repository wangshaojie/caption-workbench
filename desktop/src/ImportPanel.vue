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
      <svg class="slate" viewBox="0 0 124 104" aria-hidden="true" fill="none">
        <g transform="rotate(-12 15 36)">
          <path d="M14 36V23Q14 19 18 19H106Q110 19 110 23V36Z" fill="#53565b"/>
          <path d="M21 36 32 19H45L34 36ZM49 36 60 19H73L62 36ZM77 36 88 19H101L90 36Z" fill="#dadbdc"/>
        </g>
        <path d="M14 39H110V93Q110 98 105 98H19Q14 98 14 93Z" fill="#393c41"/>
        <path fill="#51545a" d="M14 39H110V55H14Z"/>
        <path fill="#ebebeb" d="M21 39 32 55H45L34 39ZM49 39 60 55H73L62 39ZM77 39 88 55H101L90 39Z"/>
        <path d="M14 39V28Q14 25 17 25H20Q23 25 25 28L36 43V55H14Z" fill="#2b2d31"/>
        <g fill="#80848a"><circle cx="20" cy="31" r="2"/><circle cx="20" cy="49" r="2"/><circle cx="30" cy="49" r="2"/></g>
        <g fill="currentColor">
          <rect x="31" y="69" width="18" height="5" rx="1"/>
          <rect x="53" y="69" width="40" height="5" rx="1"/>
          <rect x="37" y="80" width="50" height="5" rx="1"/>
        </g>
      </svg>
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
