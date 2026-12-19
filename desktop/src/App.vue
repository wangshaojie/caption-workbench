<script setup lang="ts">
import { onMounted, onUnmounted, computed } from 'vue'
import { Check, Settings, LoaderCircle } from 'lucide-vue-next'
import { bridge } from './bridge'
import { w, steps, canGo, locked, poll, report, importMedia, go, showModal, batch, type Panel } from './workbench'
import ImportPanel from './ImportPanel.vue'
import BatchPage from './BatchPage.vue'
import Preview from './Preview.vue'
import CueList from './CueList.vue'
import Recognition from './Recognition.vue'
import StylePanel from './StylePanel.vue'
import ExportPanel from './ExportPanel.vue'
import Dialogs from './Dialogs.vue'
import Feedback from './Feedback.vue'
import TranslationProgress from './TranslationProgress.vue'
import { languageTask, videoExport } from './workbench'

const titles=computed(()=>({import:'导入视频',recognize:'生成字幕',style:'校对与样式',
  export:w.state&&!w.hasVideo?'导出字幕':'导出视频',batch:'批量添加字幕'}))
const content={recognize:Recognition,style:StylePanel,export:ExportPanel}
const inspector=computed(()=>content[w.panel as keyof typeof content])
const activeStep=computed(()=>steps.indexOf(w.panel as typeof steps[number]))
const batchRunning=computed(()=>w.panel==='batch'&&batch.running)
const longTask=computed(()=>w.busy && w.busy!=='正在处理' && w.busy!=='正在准备识别' && !videoExport.active)
function navigate(panel:Panel) {
  if(panel!==w.panel) go(panel)
  else if(panel==='import') void importMedia()
}
let interval:number
onMounted(async()=>{
  interval=window.setInterval(()=>void poll(),1300)
  try { w.service=await bridge.settings() } catch(e) {report(e)}
})
onUnmounted(()=>clearInterval(interval))
</script>

<template>
  <header class="topbar">
    <h1><img class="brand-mark" src="/icons/icon_256x256.png" alt=""><span class="brand-text">字幕工作台</span></h1>
    <nav aria-label="制作步骤">
      <button v-for="(id,i) in steps" :key="id" :class="{active:id===w.panel,done:i<activeStep}"
        :aria-label="'第 '+(i+1)+' 步，'+titles[id]"
        :aria-current="id===w.panel?'step':undefined" :disabled="locked || !canGo(id) || batchRunning"
        @click="navigate(id)">
        <span aria-hidden="true"><Check v-if="i<activeStep && canGo(id)"/><template v-else>0{{i+1}}</template></span>{{titles[id]}}
      </button>
    </nav>
    <button class="settings" @click="showModal('settings')" :disabled="locked || batchRunning"><Settings/>设置</button>
  </header>
  <main tabindex="-1" :aria-label="titles[w.panel]" :data-step="w.panel" @dragover.prevent @drop.prevent>
    <ImportPanel v-if="w.panel==='import'"/>
    <BatchPage v-else-if="w.panel==='batch'"/>
    <template v-else>
      <section class="panel workspace" :class="{editing:w.panel==='style'}">
        <Preview/>
        <CueList v-if="w.panel==='style'"/>
      </section>
      <aside class="panel inspector" :aria-label="titles[w.panel]">
        <component :is="inspector"/>
      </aside>
    </template>
  </main>
  <TranslationProgress v-if="languageTask.active&&!w.modal"/>
  <div class="toast" v-else-if="longTask && !w.modal" role="status"><LoaderCircle class="spin"/>{{w.busy}}…</div>
  <Feedback v-else-if="!w.modal"/>
  <Dialogs v-if="w.modal" :key="w.modal"/>
</template>
