<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { LoaderCircle } from 'lucide-vue-next'
import { languageTask, cancelLanguage, clock, w } from './workbench'

const now=ref(performance.now())
const timer=window.setInterval(()=>{now.value=performance.now()},1000)
onUnmounted(()=>window.clearInterval(timer))
const remaining=computed(()=>Math.ceil((languageTask.estimatedEnd-now.value)/1000)*1000)
</script>
<template>
  <div :class="w.modal?'inline-feedback':'toast'" role="status">
    <LoaderCircle class="spin"/>
    <span>
      {{languageTask.stopping?'正在停止，请等待已发出的请求结束':w.busy}} · {{languageTask.done}} / {{languageTask.total}} 条
      <template v-if="languageTask.workerLimit&&!languageTask.stopping"> · 服务限流，调整为{{languageTask.workerLimit===1?'逐批处理':languageTask.workerLimit+' 批并发'}}</template>
      <template v-else-if="languageTask.retryBatch&&!languageTask.stopping"> · 正在重试 {{languageTask.retryBatch}} 条</template>
      <template v-else-if="remaining>0&&!languageTask.stopping"> · 预计剩余 {{clock(remaining)}}</template>
    </span>
    <button type="button" :disabled="languageTask.stopping" @click="cancelLanguage">
      {{languageTask.correcting?'停止校正':'停止翻译'}}
    </button>
  </div>
</template>
<style scoped>
button{flex:none;color:inherit;border:1px solid currentColor;font-size:.9em;padding:.3em .6em}
.inline-feedback{justify-content:flex-start}
button:disabled{opacity:.65}
</style>
