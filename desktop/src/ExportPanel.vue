<script setup lang="ts">
import { watch,computed } from 'vue'
import { CheckCircle2, FolderOpen, Download, LoaderCircle, ArrowLeft, Play, Plus, SlidersHorizontal } from 'lucide-vue-next'
import { bridge } from './bridge'
import { w, prefs, locked, target, format, languages, exportMissing, exportProblem, exportFile, importMedia, run, go, showModal, videoExport, cancelExport, clock } from './workbench'
import PunctuationToggle from './PunctuationToggle.vue'
const options=[
  {id:'burn',name:'压制字幕到视频',hint:'保留所选样式，字幕固定在 MP4 中。'},
  {id:'soft',name:'添加可切换字幕轨',hint:'播放器可关闭字幕，样式由播放器决定。'},
  {id:'file',name:'仅导出字幕文件',hint:'单独保存字幕，不生成视频。'}
]
const title=computed(()=>w.output==='file'?'导出字幕文件':'导出带字幕视频')
// FFmpeg may still be moving MP4 metadata or flushing the file at the last timestamp.
const percent=computed(()=>videoExport.totalMs
  ? Math.min(99,Math.floor(videoExport.processedMs*100/videoExport.totalMs)) : undefined)
const stage=computed(()=>videoExport.finishing?'正在完成写入':w.output==='soft'?'正在写入字幕轨':'正在压制字幕')
watch(()=>[w.track,w.output,format.value,w.skipPending,prefs.stripPunctuation],()=>w.exported=null)
</script>
<template>
  <div class="pane" v-if="!w.exported">
    <h2>导出设置</h2>
    <fieldset :disabled="locked">
      <label class="choice" v-for="opt in options" :class="{chosen:opt.id===w.output}">
        <input type="radio" name="mode" v-model="w.output" :value="opt.id">
        <span><b>{{opt.name}}</b><small>{{opt.hint}}</small></span>
      </label>
      <label v-if="w.output==='file'" class="field">字幕格式<select v-model="w.fileFormat">
        <option value="srt">SRT · 通用字幕</option><option value="vtt">VTT · 网页字幕</option><option value="ass">ASS · 保留样式</option><option value="json">JSON · 全部轨道</option>
      </select></label>
      <label v-if="w.output==='soft'" class="field">视频格式<select v-model="w.softFormat"><option value="mp4">MP4</option><option value="mkv">MKV</option></select></label>
      <template v-if="w.output!=='file'&&w.audioTracks>1">
        <label class="field">成片音轨<select v-model.number="w.audioTrack">
          <option v-for="n in w.audioTracks" :value="n-1">音轨 {{n}}{{w.state?.audio_track===n-1?' · 识别音轨':''}}</option>
        </select></label>
        <label class="row"><input type="checkbox" v-model="w.allAudio">保留其他音轨，所选轨默认播放</label>
      </template>
      <label v-if="format!=='json'" class="field">字幕内容<select v-model="w.track">
        <option value="source">原文</option><option value="target">译文 · {{languages[target]||target}}</option>
        <option value="bilingual">双语 · {{languages[target]||target}} + 原文</option>
      </select></label>
      <PunctuationToggle v-model="prefs.stripPunctuation"/>
      <label class="row" v-if="w.state?.pending.length&&format!=='json'"><input type="checkbox" v-model="w.skipPending">允许省略 {{w.state.pending.length}} 条待校对行</label>
      <p v-if="exportProblem" class="warn">{{exportProblem}}</p>
      <p v-else-if="prefs.stripPunctuation">原文和译文将去除标点，包括小数点。工程保留原始文字。</p>
      <p v-else>可以另存为新文件，也可以确认覆盖已有成片或字幕。导出成功后才替换，原视频和工程保留。</p>
      <button v-if="format!=='json' && w.track!=='source' && exportMissing" class="link" @click="go('style');showModal('tools')">返回校对，补齐译文</button>
    </fieldset>
  </div>
  <div v-else class="pane">
    <div class="between"><h2>导出完成</h2><strong v-if="w.output!=='file'" class="complete">100%</strong></div>
    <div class="success" role="status">
      <b><CheckCircle2/>已导出 {{w.exported.name}}</b>
    </div>
    <div class="row file-actions">
      <button v-if="w.output!=='file'" class="outline" :disabled="locked" @click="run(()=>bridge.openVideo(w.exported!.token))"><Play/>打开视频</button>
      <button class="outline" :disabled="locked" @click="run(()=>bridge.reveal(w.exported!.token))"><FolderOpen/>打开所在文件夹</button>
    </div>
    <div class="between revise">
      <button class="link" :disabled="locked" @click="go('style')"><ArrowLeft/>返回校对与样式</button>
      <button class="link" :disabled="locked" @click="w.exported=null"><SlidersHorizontal/>调整导出设置</button>
    </div>
  </div>
  <footer v-if="videoExport.active" class="export-progress">
    <div class="between">
      <span class="row" role="status"><LoaderCircle class="spin"/>{{videoExport.stopping?'正在停止导出':stage}}</span>
      <strong v-if="percent!==undefined">{{percent}}%</strong>
    </div>
    <progress aria-label="视频导出进度" :value="percent" max="100"/>
    <div class="between times">
      <span>已处理 {{clock(videoExport.processedMs)}}<template v-if="videoExport.totalMs"> / {{clock(videoExport.totalMs)}}</template></span>
      <span v-if="videoExport.remainingMs">预计剩余 {{clock(videoExport.remainingMs)}}</span>
    </div>
    <button class="outline" :disabled="videoExport.stopping" @click="cancelExport">取消导出</button>
  </footer>
  <footer v-else-if="w.exported" class="next-video">
    <p>沿用本次识别、翻译、字幕样式和导出设置</p>
    <button class="primary wide" :disabled="locked" @click="importMedia({next:true})"><Plus/>制作下一个视频</button>
  </footer>
  <footer v-else>
    <button :disabled="locked" class="link" @click="go('style')"><ArrowLeft/>返回校对与样式</button>
    <button class="primary wide" @click="run(exportFile)" :disabled="locked||!!exportProblem">
      <template v-if="w.busy.startsWith('正在导出')"><LoaderCircle class="spin"/>{{w.busy}}…</template>
      <template v-else><Download/>{{title}} · {{format.toUpperCase()}}</template>
    </button>
  </footer>
</template>
<style scoped>
.export-progress{font-variant-numeric:tabular-nums}
.export-progress strong,.spin{color:var(--accent)}
.export-progress strong,.complete{font:600 16px var(--mono)}
.complete{color:var(--good)}
.file-actions button{flex:1 0 auto;padding-inline:.65em}
.revise{margin-top:.7em}
.revise .link{color:var(--muted)}
.next-video p{text-align:center}
progress{height:7px;border:0;border-radius:4px;overflow:hidden}
progress:determinate{appearance:none}
progress::-webkit-progress-bar{background:var(--control)}
progress::-webkit-progress-value{background:var(--accent);transition:width .2s linear}
.times{flex-wrap:wrap;gap:.25em .7em;font-size:13px;color:var(--muted)}
</style>
