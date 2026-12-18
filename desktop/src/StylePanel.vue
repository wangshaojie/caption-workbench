<script setup lang="ts">
import { ArrowRight } from 'lucide-vue-next'
import { w, prefs, go, locked } from './workbench'
import StyleControls from './StyleControls.vue'
</script>
<template>
  <div class="pane">
    <StyleControls v-model:track="w.styleTrack" :styles="prefs" :disabled="locked"/>
  </div>
  <footer><button class="primary wide" :disabled="locked" @click="go('export')">{{w.hasVideo?'下一步，导出视频':'下一步，导出字幕'}}<ArrowRight/></button></footer>
</template>
