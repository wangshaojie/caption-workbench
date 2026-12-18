<script setup lang="ts">
const enabled=defineModel<boolean>({required:true})
</script>
<template>
  <label class="punctuation" title="只影响字幕列表、预览和导出。编辑时仍保留标点，包括小数点。">
    去除标点<small>原文和译文</small>
    <input v-model="enabled" type="checkbox" role="switch" aria-label="去除标点">
  </label>
</template>
<style scoped>
.punctuation{display:flex;gap:.8em;align-items:center;cursor:pointer;margin:1em 0}
small{margin:0}
input{margin-left:auto}
@media(max-height:700px){.punctuation{margin:.5em 0}}
</style>
