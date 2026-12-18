<script setup lang="ts">
import { Monitor, SpellCheck } from 'lucide-vue-next'
import { w, correctionSpeeds, type Optimization } from './workbench'
defineProps<{options:Optimization;defaults?:boolean}>()
defineEmits<{service:[]}>()
</script>
<template>
  <div class="optimization-fields">
    <div class="tabs" role="group" aria-label="优化方式">
      <button type="button" :aria-pressed="!options.ai" @click="options.ai=false"><Monitor/>本地整理</button>
      <button type="button" :aria-pressed="options.ai" @click="options.ai=true"><SpellCheck/>AI 校正</button>
    </div>
    <p v-if="!options.ai">离线替换指定错词，整理中文标点和空格。需要根据上下文判断同音字时，选择 AI 校正。</p>
    <template v-else>
      <p>结合前后文校正同音错字、专有名词和标点。会向所选服务发送字幕、相邻原文、主题和术语，可能产生费用。</p>
      <button type="button" class="link" @click="$emit('service')">{{w.service.ready?'使用大模型 · '+w.service.model:'配置大模型'}}</button>
      <label class="between speed">处理速度
        <select v-model="options.speed" aria-label="处理速度">
          <option v-for="(label,id) in correctionSpeeds" :key="id" :value="id">{{label}}</option>
        </select>
      </label>
      <p>{{defaults?'保存后用于自动校正和手动预览。':'仅用于本次校正。'}}{{options.speed==='stable'?'遇到服务限流会等待后重试。':'遇到服务限流会自动减少并发请求。'}}</p>
    </template>
    <label class="row"><input type="checkbox" v-model="options.clean">精简口头禅和无意重复，保留语气和强调</label>
    <label v-if="defaults||options.ai" class="field">视频主题
      <input v-model.trim="options.topic" maxlength="120" placeholder="例如，介绍开源语音识别工具">
    </label>
    <label class="field">人名和专业术语
      <textarea v-model="options.terms" rows="3" maxlength="4000" :placeholder="'每行一个术语，或填写常见误写和正确写法\nOpenAI\n威斯珀 → Whisper'"/>
    </label>
    <p>例如 <b>威斯珀 → Whisper</b>。每行一个，最多 60 行。{{defaults?'主题和正确写法也会作为本地识别提示，按顺序取前 200 字以内的完整条目。':'本次只优化字幕文字，不重新识别声音。'}}</p>
  </div>
</template>
<style scoped>
.optimization-fields .tabs{margin:.8em 0}
.speed{margin-top:.8em;gap:.6em;flex-wrap:wrap}
.speed select{width:min(100%,20em);padding-right:2.4em}
.optimization-fields .row{margin:1em 0}
.optimization-fields textarea{margin:0;resize:vertical;min-height:5em;line-height:1.5;font-weight:400}
.optimization-fields .field{gap:.35em}
</style>
