<script setup lang="ts">
import { LoaderCircle } from 'lucide-vue-next'
import { languageTask, cancelLanguage, w } from './workbench'
</script>
<template>
  <div :class="w.modal?'inline-feedback':'toast'" role="status">
    <LoaderCircle class="spin"/>
    <span>{{languageTask.stopping?'正在停止，请等待当前请求结束':w.busy}} · {{languageTask.done}} / {{languageTask.total}} 条</span>
    <button type="button" :disabled="languageTask.stopping" @click="cancelLanguage">停止翻译</button>
  </div>
</template>
<style scoped>
button{color:inherit;border:1px solid currentColor;font-size:.9em;padding:.3em .6em}
.inline-feedback{justify-content:flex-start}
button:disabled{opacity:.65}
</style>
