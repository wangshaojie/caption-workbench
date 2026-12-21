<script setup lang="ts">
import { computed, ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { Search, ShieldCheck, History, Ellipsis, Lock, Pencil, AlertCircle, SpellCheck } from 'lucide-vue-next'
import { w, cues, target, clock, locked, select, showModal, openOptimization, subtitleText, reviewPending } from './workbench'
const rows=computed(()=>cues.value.map(cue=>({cue,text:subtitleText(cue)})))
const pendingIds=computed(()=>new Set(reviewPending.value.map(c=>c.id)))
const visible=computed(()=>{
  const q=w.query.toLowerCase().trim()
  let list=rows.value
  if(w.reviewFilter) list=list.filter(({cue})=>pendingIds.value.has(cue.id))
  if(q) list=list.filter(({text})=>[text.source,...Object.values(text.translations)].some(s=>s.toLowerCase().includes(q)))
  return list
})
const list=ref<HTMLElement>()
const scroll=ref(0),height=ref(400)
const virtual=computed(()=>visible.value.length>80)
const rowHeight=computed(()=>rows.value.some(r=>r.text.translations[target.value]||!r.text.source)?64:42)
const start=computed(()=>virtual.value?Math.max(0,Math.floor(scroll.value/rowHeight.value)-6):0)
const stop=computed(()=>virtual.value?Math.min(visible.value.length,Math.ceil((scroll.value+height.value)/rowHeight.value)+6):visible.value.length)
const windowRows=computed(()=>visible.value.slice(start.value,stop.value))
const resize=new ResizeObserver(([entry])=>height.value=entry.contentRect.height)
function revealSelection() {
  const el=list.value
  if(!el) return
  if(!virtual.value) {
    el.querySelector('.selected')?.scrollIntoView({block:'nearest'})
    return
  }
  const idx=visible.value.findIndex(r=>r.cue.id===w.selected)
  if(idx<0) return
  const y=idx*rowHeight.value
  if(y<el.scrollTop || y+rowHeight.value>el.scrollTop+el.clientHeight) {
    el.scrollTop=Math.max(0,y-(el.clientHeight-rowHeight.value)/2)
    scroll.value=el.scrollTop
  }
}
onMounted(()=>{if(list.value) resize.observe(list.value);revealSelection()})
onUnmounted(()=>resize.disconnect())
watch(()=>w.selected,revealSelection,{flush:'post'})
watch(()=>w.query,()=>{
  scroll.value=0
  if(list.value) list.value.scrollTop=0
  if(!w.query) nextTick(revealSelection)
})
watch([rowHeight,()=>visible.value.length],()=>{
  if(list.value) scroll.value=list.value.scrollTop
},{flush:'post'})
</script>
<template>
  <section class="cue-panel">
    <div class="cue-head row">
      <h2 :title="w.project?.name">字幕列表<span>{{cues.length}}</span></h2>
      <button class="review-badge" v-if="reviewPending.length||w.reviewFilter" :class="{on:w.reviewFilter}"
        :title="w.reviewFilter?'显示全部字幕':'只看待复核的字幕'" @click="w.reviewFilter=!w.reviewFilter">待复核 {{reviewPending.length}}</button>
      <label class="search"><Search/><input type="search" v-model="w.query" aria-label="搜索字幕" placeholder="搜索字幕内容…"></label>
      <button class="optimize" :disabled="locked||!cues.length" @click="openOptimization({only:true})"><SpellCheck/>文本优化</button>
      <button :disabled="locked" @click="showModal('qc')"><ShieldCheck/>质检 {{w.state?.pending.length||''}}</button>
      <button :disabled="locked" @click="showModal('history')"><History/>历史</button>
      <button :disabled="locked" @click="showModal('tools')"><Ellipsis/>更多</button>
    </div>
    <div class="cue-grid legend"><span>序号</span><span>时间轴</span><span>字幕内容</span></div>
    <div class="cue-scroll" ref="list" @scroll="scroll=($event.target as HTMLElement).scrollTop" style="overflow-anchor:none">
      <div v-if="start" aria-hidden="true" :style="{height:start*rowHeight+'px'}"/>
      <div v-for="({cue,text},i) in windowRows" :key="cue.id" class="cue-grid cue"
        :style="virtual?{height:rowHeight+'px'}:undefined" :class="{selected:cue.id===w.selected,live:w.time>=cue.start_ms&&w.time<cue.end_ms}">
        <span>{{start+i+1}}</span>
        <button class="timing" title="定位字幕" @click="select(cue)">{{clock(cue.start_ms,true)}} – {{clock(cue.end_ms,true)}}</button>
        <div class="cue-text">
          <button class="text" :disabled="locked" @click="select(cue)" :title="text.source">
            <span>{{text.source}}<small v-if="text.translations[target]">{{text.translations[target]}}</small>
              <small v-else-if="!text.source">仅含标点，已隐藏</small></span>
            <Lock v-if="cue.locked"/><AlertCircle v-else-if="cue.review"/>
          </button>
          <button v-if="!cue.locked" class="edit" title="编辑字幕" aria-label="编辑字幕" @click="select(cue);showModal('edit')"><Pencil/></button>
        </div>
      </div>
      <div v-if="stop<visible.length" aria-hidden="true" :style="{height:(visible.length-stop)*rowHeight+'px'}"/>
      <p v-if="!visible.length">{{w.reviewFilter?'没有待复核的字幕':w.query?'没有匹配的字幕':'暂无已定时字幕，请到质检中校对。'}}</p>
    </div>
  </section>
</template>
