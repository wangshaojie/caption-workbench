<script setup lang="ts">
import { computed,ref,watch,nextTick } from 'vue'
import { Film,FileText,Upload,Play,Pause,Volume2,VolumeX,Maximize,Minimize,Info,FileAudio,RefreshCw,TriangleAlert,X,SkipBack,SkipForward } from 'lucide-vue-next'
import { w, prefs, cues, selected, select, target, clock, locked, generating, importMedia, dropMedia, showModal, report, missing, retryTranslation } from './workbench'
import { translator, translationModes, audioSignal, subtitleText, activeCues, firstAfter } from './workbench'
import { languages, resumeFollowUp, dismissFollowUp } from './workbench'

const player=ref<HTMLVideoElement>(), screen=ref<HTMLElement>()
const playing=ref(false), dragging=ref(false), failed=ref(false), full=ref(false)
const ratio=ref(16/9), volume=ref(.8)
const trackUnavailable=ref(false)
const remaining=computed(()=> {
  const lang=w.followUp?.lang
  return lang ? cues.value.filter(c=>!c.locked && !c.translations[lang]?.trim()).length : 0
})
function selectAudioTrack() {
  const el=player.value as (HTMLVideoElement & {audioTracks?:ArrayLike<{enabled:boolean}>})|undefined
  const tracks=el?.audioTracks
  trackUnavailable.value=w.audioTracks>1 && (!tracks || tracks.length!==w.audioTracks)
  if(!tracks || trackUnavailable.value) return
  for(let i=0;i<tracks.length;i++) tracks[i].enabled=i===w.audioTrack
}
watch(()=>w.audioTrack,selectAudioTrack,{flush:'post'})
let stopAt:number|undefined
const visible=computed(()=>{
  const active=activeCues.value
  if((!w.media || failed.value) && selected.value) return [selected.value]
  return active
})
const captions=computed(()=>{
  if(w.panel==='recognize') return []
  const styling=w.panel==='style'
  const sample=styling && w.styleTrack==='target' && !playing.value && visible.value.length>0
    && !visible.value.some(c=>c.translations[target.value])
  const showSource=w.track!=='target' || (styling && w.styleTrack==='source')
  const showTarget=w.track!=='source' || (styling && w.styleTrack==='target')
  const lines=visible.value.map(subtitleText)
  const source=lines.map(c=>c.source).filter(Boolean).join('\n')
  const translation=lines.map(c=>c.translations[target.value]).filter(Boolean).join('\n')
  const targetLine={id:'target' as const,style:prefs.translationStyle,text:showTarget && (translation || (sample && '译文样式示例'))}
  const sourceLine={id:'source' as const,style:prefs.style,text:showSource && source}
  const ordered=prefs.bilingualOrder==='source-top'?[sourceLine,targetLine]:[targetLine,sourceLine]
  return ordered.filter(line=>line.text)
})
// At a shared edge the outer line reserves room for its full wrapped height.
const groups=computed(()=>['top','center','bottom'].map(position=>{
  const lines=captions.value.filter(line=>line.style.position===position)
  const top=position==='top'
  const edge=lines[top?0:lines.length-1]?.style.margin ?? 0
  const inset=Math.max(0,(lines[top?1:0]?.style.margin ?? 0)-edge)
  const outer='minmax('+inset+'cqh,auto)'
  const placement=position==='center'
    ? {top:'50%',transform:'translateY(-50%)',gridTemplateRows:lines.length===2?'1fr 1fr':'auto'}
    : {[position]:edge+'%',gridTemplateRows:lines.length===2?(top?outer+' auto':'auto '+outer):'auto'}
  return {position,lines,placement}
}).filter(group=>group.lines.length))
const metrics=document.createElement('canvas').getContext('2d')
function presentation(s:typeof prefs.style) {
  const fontWeight=s.bold?700:400, fontFamily=s.font+', sans-serif'
  // ASS sizes include the font ascent and descent. CSS sizes use the em square.
  if(metrics) metrics.font=fontWeight+' 1000px '+fontFamily
  const bounds=metrics?.measureText('Mg')
  const scale=bounds?1000/((bounds.fontBoundingBoxAscent+bounds.fontBoundingBoxDescent)||1000):1
  return {color:s.color,fontFamily,fontWeight,
    fontSize:s.size*scale/10.8+'cqh',lineHeight:s.size/10.8+'cqh',
    WebkitTextStroke:s.box?'0':(2*s.outline/10.8)+'cqh '+s.stroke,
    backgroundColor:s.box?s.stroke:'transparent',padding:s.box?s.outline/10.8+'cqh':'0'}
}
const appearances=computed(()=>({
  source:presentation(prefs.style),target:presentation(prefs.translationStyle)
}))
function metadata() {
  const el=player.value!
  selectAudioTrack()
  ratio.value=el.videoWidth&&el.videoHeight?el.videoWidth/el.videoHeight:16/9
  el.volume=volume.value
  if(Number.isFinite(el.duration)) w.duration=Math.round(el.duration*1000)
  el.currentTime=w.time/1000
}
function tick() {
  const el=player.value!
  w.time=Math.round(el.currentTime*1000)
  if(stopAt!==undefined && w.time>=stopAt) {el.pause();stopAt=undefined}
}
function toggle() {
  const el=player.value
  if(!el) return
  stopAt=undefined
  if(el.paused) el.play().catch(report)
  else el.pause()
}
function seek(ms:number) {
  stopAt=undefined
  w.time=Math.max(0,Math.min(ms,w.duration||ms))
  if(player.value?.readyState) player.value.currentTime=w.time/1000
}
watch(()=>w.media,()=>{trackUnavailable.value=failed.value=playing.value=false;stopAt=undefined;ratio.value=16/9})
watch(()=>w.seek,async request=>{
  if(!request) return
  await nextTick()
  player.value?.pause()
  seek(request.ms)
  if(request.play && player.value) {stopAt=request.end; player.value.play().catch(report)}
})
watch(volume,v=>{if(player.value)player.value.volume=v})
function fullscreen(){
  if(document.fullscreenElement) document.exitFullscreen().catch(report)
  else screen.value?.requestFullscreen().catch(report)
}
const canPlay=computed(()=>w.media&&!failed.value)
// Cache a single SVG path for the timeline. Playback only updates the native slider.
const intervals=computed(()=>{
  if(w.panel!=='style' || !canPlay.value || !w.duration) return ''
  return cues.value.map(c=>'M'+c.start_ms+' 0H'+c.end_ms+'V12H'+c.start_ms+'Z').join('')
})
const adjacent=computed(()=>{
  const list=cues.value
  const start=visible.value[0]?.start_ms ?? w.time
  const prev=list[firstAfter(start-1)-1],next=list[firstAfter(w.time)]
  return {prev,next:next?.start_ms<w.duration?next:undefined}
})
const audioWarning=computed(()=>{
  if(!w.media || w.panel==='export') return ''
  if(audioSignal.value==='unknown' && w.panel==='recognize' && !generating.value) return '未能检查音轨是否有声，可试听后再生成字幕。'
  if(audioSignal.value!=='none' && audioSignal.value!=='silent') return ''
  const reason=audioSignal.value==='none'?'视频没有音轨':w.audioTracks>1?'音轨 '+(w.audioTrack+1)+' 全程静音':'当前音轨全程静音'
  if(w.panel==='style') return reason+'，仍可校对和导出已有字幕。'
  return reason+(w.audioTracks>1?'，请在「高级设置」切换音轨。':'，无法识别语音。')
})
const tip=computed(()=>{
  if(audioSignal.value==='checking') return '正在检查音轨是否有声音…'
  if(generating.value) return '正在本地识别，完成后自动进入「校对与样式」。'
  if(w.busy==='正在翻译字幕') return '识别完成，正在翻译字幕。'
  if(w.state) return '重新生成会保存为新工程，原工程会保留。'
  return '生成后自动保存到本机，进入「校对与样式」。'
})
</script>

<template>
  <div v-if="w.panel==='style' && w.followUp" class="translation-alert" role="status">
    <div>
      <b>上次处理未完成</b>
      <p v-if="w.followUp.optimize">将按当前设置继续{{prefs.optimization.ai?' AI 校正，可能产生费用':'本地整理'}}</p>
      <p v-if="w.followUp.lang">用{{translationModes[translator]}}补齐 {{remaining}} 条{{languages[w.followUp.lang]||w.followUp.lang}}译文，已有译文保留{{translator==='llm'?'。调用服务可能产生费用':''}}</p>
    </div>
    <div class="row">
      <button :disabled="locked" @click="dismissFollowUp">跳过</button>
      <button class="outline" :disabled="locked" @click="resumeFollowUp">继续处理</button>
    </div>
  </div>
  <div v-else-if="w.panel==='style' && w.translationError" class="translation-alert" role="alert">
    <div>
      <b><TriangleAlert/>翻译未完成</b>
      <span>原文已保留，已翻译 {{cues.length-missing}} / {{cues.length}} 条 · {{translationModes[translator]}}</span>
      <p>{{w.translationError}}</p>
    </div>
    <div class="row">
      <button :disabled="locked" @click="showModal('settings','translation')">翻译设置</button>
      <button class="outline" :disabled="locked" @click="retryTranslation"><RefreshCw/>重试翻译</button>
      <button :disabled="locked" aria-label="关闭翻译提示" @click="w.translationError=''"><X/></button>
    </div>
  </div>
  <div v-else class="panel-title">
    <h2><Film/>{{!w.media?'字幕预览':w.hasVideo?'视频预览':'音频预览'}}</h2>
    <button v-if="w.media" class="filename" title="更换视频" :disabled="locked" @click="importMedia()"><RefreshCw/><span>{{w.media.name}}</span></button>
    <small v-if="w.audioTracks>1">{{trackUnavailable?'预览仅支持默认轨 · ':''}}已选音轨 {{w.audioTrack+1}}</small>
    <div v-if="w.panel==='recognize' && !audioWarning" class="row end-links">
      <button @click="showModal('import')" :disabled="locked"><FileText/>导入字幕</button>
    </div>
  </div>
  <div class="player" ref="screen" @fullscreenchange="full=!!screen?.matches(':fullscreen')">
    <div class="screen" :class="{dragging}" @dragover.prevent="dragging=!locked" @dragleave="dragging=false" @drop.prevent="dragging=false;dropMedia($event)">
      <div class="stage" :style="{'--ratio':ratio}">
        <video v-if="w.media" ref="player" :key="w.media.token" :src="w.media.url" preload="auto"
          @timeupdate="tick" @loadedmetadata="metadata" @error="failed=true" @play="playing=true" @pause="playing=false" @click="toggle"/>
        <div v-if="!w.media" class="center-hint">
          <span>{{w.state?.media?'请载入工程原视频以预览':'载入视频后可导出带字幕 MP4'}}</span>
          <button class="primary" :disabled="locked" @click="importMedia()"><Upload/>导入视频</button>
        </div>
        <div v-else-if="failed" class="center-hint">播放器不支持此编码，仍可用 FFmpeg 识别和导出。</div>
        <div v-else-if="!w.hasVideo" class="center-hint"><FileAudio :size="42"/>{{w.media.name}}</div>
        <div v-if="captions.length" class="caption-bounds">
          <div v-for="group in groups" :key="group.position" class="caption-group" :data-position="group.position" :style="group.placement">
            <div v-for="line in group.lines" :key="line.id" class="caption" :data-track="line.id" :style="appearances[line.id]">{{line.text}}</div>
          </div>
        </div>
      </div>
    </div>
    <div class="controls">
      <button v-if="intervals" title="上一条字幕" aria-label="上一条字幕" :disabled="!adjacent.prev" @click="adjacent.prev && select(adjacent.prev)"><SkipBack/></button>
      <button class="play" :aria-label="playing?'暂停':'播放'" :disabled="!canPlay" @click="toggle"><Pause v-if="playing" fill="currentColor"/><Play v-else fill="currentColor"/></button>
      <button v-if="intervals" title="下一条字幕" aria-label="下一条字幕" :disabled="!adjacent.next" @click="adjacent.next && select(adjacent.next)"><SkipForward/></button>
      <span><b>{{clock(w.time)}}</b> / {{clock(w.duration)}}</span>
      <div class="scrub" :class="{marked:intervals}" :style="{'--fill':100*w.time/(w.duration||1)+'%'}">
        <svg v-if="intervals" :viewBox="'0 0 '+w.duration+' 12'" preserveAspectRatio="none" aria-hidden="true">
          <path :d="intervals" vector-effect="non-scaling-stroke"/>
        </svg>
        <input type="range" class="timeline" aria-label="播放位置" :aria-valuetext="clock(w.time,true)" :disabled="!canPlay" min="0" :max="w.duration||1" :value="w.time" @input="seek(Number(($event.target as HTMLInputElement).value))">
      </div>
      <button aria-label="切换静音" @click="volume=volume?0:.8"><Volume2 v-if="volume"/><VolumeX v-else/></button>
      <input type="range" aria-label="音量" v-model.number="volume" min="0" max="1" step=".01" :style="{'--fill':volume*100+'%'}">
      <button aria-label="切换全屏" @click="fullscreen" :disabled="!w.media"><Minimize v-if="full"/><Maximize v-else/></button>
    </div>
  </div>
  <div v-if="audioWarning" class="tip audio-warning" role="alert">
    <TriangleAlert/><span>{{audioWarning}}</span>
    <button v-if="w.panel==='recognize'" class="outline" title="导入 SRT 或 VTT 字幕" :disabled="locked" @click="showModal('import')"><FileText/>导入字幕</button>
  </div>
  <div v-else-if="w.panel==='recognize'" class="tip" role="status"><Info/><span>{{tip}}</span></div>
</template>
