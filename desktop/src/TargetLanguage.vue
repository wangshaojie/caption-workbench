<script setup lang="ts">
import { computed } from 'vue'
import { languages, onlineTarget, type TranslationMode } from './workbench'

const props=defineProps<{provider:TranslationMode;source:string}>()
const language=defineModel<string>({required:true})
const automatic=defineModel<boolean>('automatic',{required:true})
const choice=computed({
  get:()=>props.provider==='online' && automatic.value?'auto':language.value,
  set:(value:string)=>{
    if(props.provider==='online') automatic.value=value==='auto'
    if(value!=='auto') language.value=value
  }
})
const destination=computed(()=>onlineTarget(props.source,language.value))
</script>
<template>
  <select v-model="choice">
    <option v-if="provider==='online'" value="auto">{{source?'自动 → '+(languages[destination]||destination):'自动中英互译'}}</option>
    <option v-for="(name,id) in languages" :key="id" :value="id" :disabled="provider==='offline'&&!['zh','en'].includes(id)">{{name}}</option>
    <option v-if="!languages[language]" :value="language">{{language}}</option>
  </select>
</template>
