<script setup lang="ts">
defineProps<{label:string;path?:string}>()
</script>
<template>
  <div v-if="path" class="install-path">
    <span>{{label}}</span>
    <code :title="path">{{path}}</code>
  </div>
</template>
<style scoped>
.install-path{display:flex;align-items:baseline;gap:.2em .7em;flex-wrap:wrap;min-width:0;font-size:12px;line-height:1.45;color:var(--muted);margin:.35em 0}
code{min-width:0;overflow-wrap:anywhere;user-select:all;cursor:text;font-family:var(--mono);color:var(--text)}
</style>
