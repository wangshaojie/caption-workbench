<script setup lang="ts">
import { computed } from 'vue'
import { SpellCheck, CircleAlert, ArrowRight, Volume2 } from 'lucide-vue-next'
import { w, locked, review, selected, clock, previewOptimization, finishOptimization, run, openLlmSettings } from './workbench'
import OptimizationFields from './OptimizationFields.vue'
defineEmits<{close:[]}>()
const count=computed(()=>review.changes.filter(c=>c.checked).length)
</script>
<template>
  <fieldset :disabled="locked">
    <template v-if="!review.changes.length">
      <div class="between">
        <b>优化范围</b>
        <select aria-label="优化范围" v-model="review.only">
          <option :value="false">全部未锁定字幕</option>
          <option :value="true" :disabled="!selected||selected.locked">仅选中句</option>
        </select>
      </div>
      <OptimizationFields :options="review.options" @service="openLlmSettings"/>
      <p v-if="review.options.ai&&review.glossary">同时应用术语表 {{review.glossary.name}}</p>
    </template>
    <template v-else>
      <div class="between">
        <h2>建议修改 {{review.changes.length}} 条</h2>
        <button class="link" @click="review.changes=[]">调整优化选项</button>
      </div>
      <p>点击「应用」后，勾选的修改才会更新到字幕列表。时间轴、锁定字幕和已有译文保持不变，可在历史中恢复原文。</p>
      <div class="between choices">
        <b>已选 {{count}} 条</b>
        <div>
          <button @click="review.changes.forEach(c=>c.checked=!c.warning)">选择未标记项</button>
          <button @click="review.changes.forEach(c=>c.checked=false)">清空选择</button>
        </div>
      </div>
      <div class="changes">
        <div v-for="change in review.changes" :key="change.id" class="suggestion" :class="{picked:change.checked}">
          <label>
            <input type="checkbox" v-model="change.checked" :aria-label="'采用 '+clock(change.original.start_ms,true)+' 的修改'">
            <span>
              <small>{{clock(change.original.start_ms,true)}}<b v-if="change.warning"><CircleAlert/>{{change.warning}}，请核对</b></small>
              <span class="before">{{change.original.source}}</span>
              <span class="after"><ArrowRight/>{{change.text}}</span>
            </span>
          </label>
          <button class="link" v-if="w.media&&w.audioTracks" :disabled="change.original.start_ms>=w.duration"
            @click="w.seek={ms:change.original.start_ms,play:true,end:change.original.end_ms}"><Volume2/>试听</button>
        </div>
      </div>
    </template>
    <div class="between bottom">
      <button @click="$emit('close')">保留原文</button>
      <button v-if="!review.changes.length" class="primary" @click="run(previewOptimization)"><SpellCheck/>预览修改</button>
      <button v-else class="primary" :disabled="!count" @click="run(finishOptimization)">应用 {{count}} 条</button>
    </div>
  </fieldset>
</template>
<style scoped>
select{width:auto}
.choices{margin-top:.8em;font-size:.92em}
.changes{max-height:48vh;overflow:auto;padding-right:4px}
.suggestion{display:flex;align-items:flex-start;gap:.75em;padding:.75em;border:1px solid var(--line);border-radius:var(--radius);margin:.5em 0}
.suggestion label{display:flex;align-items:flex-start;gap:.75em;flex:1;cursor:pointer;min-width:0}
.suggestion label>span{min-width:0}
.suggestion button{padding:0}
.suggestion input{margin-top:.15em}
.picked{background:var(--tint);border-color:var(--picked-border)}
.suggestion small,.suggestion b,.after{display:flex;align-items:center;gap:.5em;margin:0}
.suggestion small{flex-wrap:wrap;font-variant-numeric:tabular-nums}
.suggestion b{color:var(--warn)}
.before,.after{overflow-wrap:anywhere;white-space:pre-wrap}
.before{display:block;color:var(--muted);margin:.25em 0}
.after{color:var(--good)}
</style>
