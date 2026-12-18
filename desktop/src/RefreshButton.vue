<script setup lang="ts">
import { ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { run } from './workbench'

const props=defineProps<{refresh:()=>Promise<unknown>}>()
const refreshing=ref(false)
async function check() {
  refreshing.value=true
  try {await run(props.refresh)}
  finally {refreshing.value=false}
}
</script>
<template>
  <button type="button" :aria-busy="refreshing" @click="check">
    <RefreshCw :class="{spin:refreshing}"/>{{refreshing?'刷新中':'刷新'}}
  </button>
</template>
<style scoped>
button{min-width:6.3em}
</style>
