<script setup lang="ts">
import {computed,ref} from 'vue'
import { Play,Lock,LockOpen } from 'lucide-vue-next'
import { w, prefs, target, locked, selected, notify, run, cmd, refresh, showModal, select } from './workbench'
const item=computed(()=>w.state?.pending.find(p=>p.line===w.pendingLine))
const pending=w.modal==='pending'
const start=ref(pending?w.time:selected.value!.start_ms)
const end=ref(pending?w.time+1000:selected.value!.end_ms)
type Track='source'|'target'|'dubbing'
const track=ref<Track>('source')
const original=computed(()=>track.value==='source'?selected.value?.source:
  track.value==='target'?selected.value?.translations[target.value]:selected.value?.dubbing?.[target.value])
const draft=ref(original.value||'')
const dirty=computed(()=>!pending&&(draft.value!==(original.value||'')||start.value!==selected.value?.start_ms||end.value!==selected.value?.end_ms))
defineExpose({dirty})
function switchTrack(id:Track) {
  if(dirty.value&&!confirm('放弃未保存的修改并切换轨道？')) return
  track.value=id
  draft.value=original.value||''
  start.value=selected.value!.start_ms
  end.value=selected.value!.end_ms
}
async function save() {
  const times={start:start.value,end:end.value}
  if(pending) await cmd('resolve',{...times,line:w.pendingLine})
  else {
    if(!draft.value.trim()) throw Error('字幕不能为空')
    await cmd('edit',{...times,id:w.selected,text:draft.value,lang:track.value==='source'?'':target.value,dubbing:track.value==='dubbing'})
  }
  await refresh()
  if(pending) showModal('qc')
  else {
    w.modal=''
    if(selected.value) select(selected.value)
    notify('已保存字幕改动')
  }
}
</script>
<template>
  <form @submit.prevent="run(save)">
    <fieldset :disabled="locked">
      <h3 v-if="pending">第 {{w.pendingLine}} 行 · {{item?.text}}</h3>
      <template v-else>
        <div class="between">
          <div class="segments">
            <button type="button" :aria-pressed="track==='source'" @click="switchTrack('source')">原文</button>
            <button type="button" :aria-pressed="track==='target'" @click="switchTrack('target')">译文 · {{target}}</button>
            <button type="button" :aria-pressed="track==='dubbing'" @click="switchTrack('dubbing')">配音稿 · {{target}}</button>
          </div>
          <button type="button" :disabled="dirty" @click="run(async()=>{await cmd('edit',{id:w.selected,lock:!selected?.locked});await refresh()})">
            <Lock v-if="selected?.locked"/><LockOpen v-else/>{{selected?.locked?'解锁':'锁定'}}
          </button>
        </div>
        <textarea aria-label="字幕文本" :disabled="selected?.locked" v-model="draft" rows="4" maxlength="8192" required/>
        <p v-if="prefs.stripPunctuation && track!=='dubbing'">此处保留标点，预览和导出时会自动去除。</p>
        <p v-if="selected?.review">{{selected.review}}</p>
      </template>
      <div class="row">
        <label class="field">开始（毫秒）<input type="number" :disabled="!pending&&selected?.locked" v-model.number="start" min="0" required></label>
        <label class="field">结束（毫秒）<input type="number" :disabled="!pending&&selected?.locked" v-model.number="end" :min="start+1" required></label>
      </div>
      <div class="between bottom">
        <button type="button" :disabled="!w.media" @click="w.seek={ms:start,end,play:true}"><Play/>试听</button>
        <button class="primary" :disabled="!pending&&selected?.locked">{{pending?'保存校对':'保存'}}</button>
      </div>
    </fieldset>
  </form>
</template>
