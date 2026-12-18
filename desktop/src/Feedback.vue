<script setup lang="ts">
import {Check,CircleAlert,X} from 'lucide-vue-next'
import {w} from './workbench'
</script>
<template>
  <div v-if="w.error||w.notice" :role="w.error?'alert':'status'" :class="[w.modal?'inline-feedback':'toast',{error:w.error}]">
    <CircleAlert v-if="w.error"/><Check v-else/><span>{{w.error||w.notice}}</span>
    <button aria-label="关闭消息" @click="w.error=w.notice=''"><X/></button>
  </div>
</template>
