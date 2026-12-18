<script setup lang="ts">
import { computed } from 'vue'
import { RotateCcw } from 'lucide-vue-next'
import { baseStyle, baseTranslationStyle } from './workbench'
import PunctuationToggle from './PunctuationToggle.vue'
const props=defineProps<{styles:{style:typeof baseStyle;translationStyle:typeof baseTranslationStyle;stripPunctuation:boolean}; disabled:boolean}>()
const track=defineModel<'source'|'target'>('track',{required:true})
const presets=[
  {name:'经典白字',color:'#ffffff',stroke:'#000000',box:false,outline:3},
  {name:'亮黄强调',color:'#ffdf00',stroke:'#000000',box:false,outline:4},
  {name:'黑底白字',color:'#ffffff',stroke:'#000000',box:true,outline:6}
]
const positions={top:'顶部',center:'居中',bottom:'底部'}
const colors={color:'文字颜色',stroke:'描边颜色'}
const translated=computed(()=>track.value==='target')
const s=computed(()=>translated.value?props.styles.translationStyle:props.styles.style)
function resetStyle() {Object.assign(s.value,translated.value?baseTranslationStyle:baseStyle)}
function apply({name,...style}:typeof presets[number]) {Object.assign(s.value,style)}
</script>
<template>
  <div>
    <div class="between">
      <h2>字幕样式</h2>
      <button type="button" :disabled="disabled" @click="resetStyle"><RotateCcw/>重置{{translated?'译文':'原文'}}样式</button>
    </div>
    <fieldset :disabled="disabled">
      <PunctuationToggle v-model="styles.stripPunctuation"/>
    </fieldset>
    <fieldset :disabled="disabled" class="styles">
      <div class="style-tracks" role="group" aria-label="编辑字幕样式">
        <button type="button" :aria-pressed="!translated" @click="track='source'">
          <span :style="{backgroundColor:props.styles.style.color}"></span>原文样式
        </button>
        <button type="button" :aria-pressed="translated" @click="track='target'">
          <span :style="{backgroundColor:props.styles.translationStyle.color}"></span>译文样式
        </button>
      </div>
      <div class="presets">
        <button type="button" v-for="p in presets" :title="p.name" :aria-label="p.name" :aria-pressed="s.color===p.color&&s.box===p.box&&s.stroke===p.stroke&&s.outline===p.outline" @click="apply(p)">
          <span :style="{color:p.color,background:p.box?'black':''}">字幕</span>
        </button>
      </div>
      <label>字体<select v-model="s.font">
        <option value="Microsoft YaHei">微软雅黑</option><option value="SimHei">黑体</option>
        <option value="SimSun">宋体</option><option value="KaiTi">楷体</option><option>Arial</option><option>Noto Sans CJK SC</option>
      </select></label>
      <label>字号<input type="range" min="20" max="100" v-model.number="s.size" :style="{'--fill':(s.size-20)*1.25+'%'}"><output>{{s.size}}</output></label>
      <label v-for="(name,key) in colors">{{key==='stroke'&&s.box?'底色':name}}
        <span class="swatch"><input type="color" v-model="s[key]">{{s[key].toUpperCase()}}</span>
      </label>
      <label>{{s.box?'底框间距':'描边'}}<input type="range" min="0" max="10" v-model.number="s.outline" :style="{'--fill':s.outline*10+'%'}"><output>{{s.outline}}</output></label>
      <div class="position">位置<div class="segments">
        <button type="button" v-for="(name,id) in positions" :aria-pressed="s.position===id" @click="s.position=id">{{name}}</button>
      </div></div>
      <label>边距<input type="range" min="0" max="35" :disabled="s.position==='center'" v-model.number="s.margin" :style="{'--fill':s.margin*100/35+'%'}"><output>{{s.margin}}%</output></label>
      <p>样式适用于压制视频和 ASS 字幕。</p>
    </fieldset>
  </div>
</template>
