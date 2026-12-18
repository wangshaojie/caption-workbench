<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { X, Languages, LoaderCircle, Settings, FileText, FileJson, ListChecks } from 'lucide-vue-next'
import type { Issue } from './bridge'
import { w, prefs, languages, target, selected, locked, cues, jobLabels, stageLabels, clock, jobAction, openOptimization,
  notify, showModal, cmd, refresh, chooseAux, openProject, run, select, language, generate, qc, type Modal } from './workbench'
import Feedback from './Feedback.vue'
import EditCue from './EditCue.vue'
import SettingsPanel from './SettingsPanel.vue'
import OptimizationDialog from './OptimizationDialog.vue'
import { translator, translationModes, translationHint, languageTask, canTranscribe, jobPage, turnJobPage, sourceLanguage, reviewPending, retranslatePending } from './workbench'
import TargetLanguage from './TargetLanguage.vue'
import TranslationProgress from './TranslationProgress.vue'
const names:Record<Modal,string>={'':'',settings:'设置',optimize:'文本优化',tasks:'识别任务',tools:'字幕工具',edit:'编辑字幕',import:'导入字幕',history:'历史版本',qc:'字幕质检',pending:'校对未匹配行'}
const dialog=ref<HTMLDialogElement>()
const maxCps=ref<number>(), translated=ref(false), width=ref(36), translatedLayout=ref(false)
const start=ref(w.time),end=ref(Math.min(w.duration,w.time+10000))
const custom=ref(!languages[target.value])
const choice=computed({
  get:()=>w.variant==='dubbing'?target.value:prefs.target,
  set:value=>{
    if(w.variant==='dubbing' && translator.value==='online') prefs.autoOnlineTarget=false
    prefs.target=value
  }
})
const goal=computed(()=>translator.value==='online' && prefs.autoOnlineTarget && !sourceLanguage.value && w.variant==='subtitles'
  ?'自动中英互译':languages[target.value]||target.value)
function automaticProject(path:unknown) {
  const name=typeof path==='string'?path.split(/[\\/]/).pop():''
  return name && /-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}\.db$/.test(name)?name:''
}
const editor=ref<InstanceType<typeof EditCue>>()
function close() {
  if(w.busy || (editor.value?.dirty&&!confirm('放弃这次未保存的编辑？'))) return
  w.modal=''
  w.error=''
}
onMounted(()=>{
  dialog.value?.showModal()
  if(w.modal==='qc') void run(()=>qc())
})
function jump(issue:Issue) {
  const cue=cues.value.find(c=>c.id===issue.cue_id)
  if(cue) {
    w.query=''
    select(cue)
    showModal('edit')
  } else if(issue.line) {
    w.pendingLine=issue.line
    showModal('pending')
  }
}
</script>
<template>
  <dialog ref="dialog" :class="{preferences:w.modal==='settings'}" @cancel.prevent="close" @click.self="close" aria-labelledby="dialogTitle">
    <div class="dialog-body">
      <header class="between">
        <h2 id="dialogTitle">{{names[w.modal]}}</h2>
        <button aria-label="关闭" :disabled="!!w.busy" @click="close"><X/></button>
      </header>
      <TranslationProgress v-if="languageTask.active"/>
      <Feedback v-else/>
      <div class="dialog-content">
        <SettingsPanel v-if="w.modal==='settings'" @close="close"/>
        <OptimizationDialog v-else-if="w.modal==='optimize'" @close="close"/>
        <template v-else-if="w.modal==='import'">
          <p>导入后选择一个新的 .db 文件保存工程，已有视频会继续用于预览和导出。</p>
          <button class="choice" :disabled="locked" @click="openProject('subtitles')"><FileText/><span><b>导入 SRT / VTT</b><small>使用已有字幕，跳过语音识别</small></span></button>
          <button class="choice" :disabled="locked" @click="openProject('script')"><FileJson/><span><b>原稿 + 时间戳</b><small>依次选择 TXT 原稿和词级 JSON 文件</small></span></button>
        </template>
        <EditCue v-else-if="w.modal==='edit'||w.modal==='pending'" ref="editor"/>
        <template v-else-if="w.modal==='tasks'">
          <div v-if="jobPage.index||jobPage.more" class="between">
            <button :disabled="!jobPage.index" @click="turnJobPage(-1)">上一页</button>
            <span>第 {{jobPage.index+1}} 页</span>
            <button :disabled="!jobPage.more" @click="turnJobPage(1)">下一页</button>
          </div>
          <div class="item" v-for="j in w.jobs" :key="j.id">
            <div class="between"><b>{{jobLabels[j.status]}} · {{Math.round(Number(j.progress||0)*100)}}%</b><span>{{j.id.slice(0,10)}}</span></div>
            <p>{{j.payload?.project}}</p>
            <p v-for="s in j.steps">{{stageLabels[s.name]}} · {{jobLabels[s.status]}}</p>
            <p v-if="j.error" class="error">{{j.error}}</p>
            <button v-if="j.status==='succeeded'&&automaticProject(j.payload?.project)" class="link"
              @click="openProject('project',automaticProject(j.payload?.project))">打开此工程</button>
            <p v-if="j.status==='running'&&j.cancel_requested">正在取消识别…</p>
            <div class="row" v-else-if="['running','queued'].includes(j.status)">
              <button @click="jobAction(j,'cancel')">取消</button><button class="outline" @click="jobAction(j,'run')">启动 / 恢复</button>
            </div>
            <div class="row" v-else-if="j.status==='failed'">
              <button class="outline" @click="jobAction(j,'retry')">继续 / 重试</button>
              <button @click="jobAction(j,'retry','transcribe')">从识别重试</button>
            </div>
          </div>
          <p v-if="!w.jobs.length">暂无识别任务</p>
        </template>
        <template v-else-if="w.modal==='qc'">
          <div class="row">
            <input type="number" v-model.number="maxCps" placeholder="每秒字符上限（可选）" min="1">
            <label class="row"><input type="checkbox" v-model="translated">检查译文</label>
            <button class="primary" @click="run(()=>qc(maxCps,translated))" :disabled="locked">运行质检</button>
          </div>
          <button class="item issue" v-for="issue in w.issues" @click="jump(issue)">
            <b :class="{error:issue.level==='error'}">{{issue.level==='error'?'错误':'提示'}}</b>
            {{issue.time_ms!=null?clock(issue.time_ms,true):'第 '+issue.line+' 行'}} · {{issue.detail||issue.reason||issue.code}} {{issue.text}}
          </button>
          <p v-if="w.checked&&!w.issues.length">未发现质检问题</p>
        </template>
        <template v-else-if="w.modal==='history'">
          <b>{{w.project?.name}}</b>
          <div class="between item" v-for="r in w.revisions">
            <span>#{{r.revision}} {{r.reason}}<small>{{r.utc}} UTC</small></span>
            <button class="outline" :disabled="locked||r.revision===w.state?.revision"
              @click="run(async()=>{await cmd('restore',{revision:r.revision});await refresh();w.modal='';notify('已恢复，历史版本仍保留')})">恢复</button>
          </div>
        </template>
        <fieldset v-else-if="w.modal==='tools'" :disabled="locked">
          <h3>中文原文</h3>
          <p>在本机转换未锁定的字幕，保留时间轴和译文。可在「历史」恢复。</p>
          <button class="outline" @click="run(async()=>{
            const result=await cmd<{updated:number}>('simplify')
            if(result.updated) await refresh()
            notify(result.updated?'已将 '+result.updated+' 条原文转为简体':'未锁定的原文无需转换')
          })">原文转简体</button>
          <h3><Languages/>翻译与校正</h3>
          <div class="row" v-if="w.variant==='subtitles'">
            <label class="field">翻译方式<select v-model="translator">
              <option v-for="(label,id) in translationModes" :value="id" :key="id">{{label}}</option>
            </select></label>
            <label v-if="translator!=='llm'" class="field">原文语言<select v-model="prefs.source">
              <option value="">自动检测</option>
              <option v-for="(name,id) in languages" :key="id" :value="id">{{name}}</option>
            </select></label>
          </div>
          <p>{{w.variant==='dubbing'?'配音稿使用自定义大模型，会发送原文和上下文。':translationHint}}</p>
          <button class="link" @click="showModal('settings','translation')"><Settings/>翻译设置</button>
          <div class="row">
            <label class="field">目标语言
              <input v-if="custom" v-model.trim="prefs.target" placeholder="语言代码，如 zh-Hans" @change="w.track='source'">
              <TargetLanguage v-else v-model="choice" v-model:automatic="prefs.autoOnlineTarget"
                :provider="w.variant==='subtitles'?translator:'llm'" :source="sourceLanguage" @change="w.track='source'"/>
            </label>
            <label class="field">译文用途<select v-model="w.variant"><option value="subtitles">字幕</option><option value="dubbing">口语配音稿</option></select></label>
          </div>
          <label class="row"><input type="checkbox" v-model="custom" @change="prefs.target=custom?target:'en';prefs.autoOnlineTarget=false;w.track='source'">自定义语言代码</label>
          <label class="row"><input type="checkbox" v-model="w.resume">翻译全部时仅补齐缺失译文</label>
          <div class="row" v-if="translator==='llm'||w.variant==='dubbing'"><button class="link" @click="chooseAux('glossary')">{{w.glossary?.name||'选择术语表'}}</button><button v-if="w.glossary" @click="w.glossary=null"><X/></button></div>
          <div class="row">
            <button class="outline" :disabled="!selected" @click="run(()=>language('translate',true,w.variant))">翻译选中句</button>
            <button class="primary" @click="run(()=>language('translate',false,w.variant))">翻译全部 · {{goal}}</button>
          </div>
          <div class="row">
            <button class="outline" :disabled="!reviewPending.length" @click="run(()=>retranslatePending())">重新翻译所有待复核句 · {{reviewPending.length}}</button>
          </div>
          <div class="row">
            <button class="outline" :disabled="!selected||selected.locked" @click="openOptimization({only:true,useService:true})">校正选中句</button>
            <button class="outline" @click="openOptimization({useService:true})">校正全部</button>
          </div>
          <h3>字幕断行</h3>
          <div class="row">
            <label class="row">最大行宽<input type="number" min="8" max="160" v-model.number="width"></label>
            <label class="row"><input type="checkbox" v-model="translatedLayout">处理译文</label>
            <button class="outline" @click="run(async()=>{await cmd('layout',{width,lang:translatedLayout?target:''});await refresh();notify('已应用字幕行宽')})">重新断行</button>
          </div>
          <template v-if="w.media&&canTranscribe">
            <h3>局部重新识别</h3>
            <div class="row">
              <label class="field">开始（毫秒）<input type="number" min="0" v-model.number="start"></label>
              <label class="field">结束（毫秒）<input type="number" min="1" v-model.number="end"></label>
            </div>
            <div class="row">
              <button class="link" @click="start=w.time">当前位置为起点</button>
              <button class="link" @click="end=w.time">当前位置为终点</button>
              <button class="outline" @click="run(()=>generate({start,end}))">重识别此段</button>
            </div>
          </template>
          <button class="link" @click="showModal('tasks')"><ListChecks/>任务记录与恢复</button>
        </fieldset>
        <div class="row" v-if="w.modal!=='settings'&&w.busy&&!languageTask.active"><LoaderCircle class="spin"/>{{w.busy}}…</div>
      </div>
    </div>
  </dialog>
</template>
